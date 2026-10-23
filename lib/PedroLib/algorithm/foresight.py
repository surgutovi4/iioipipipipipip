from __future__ import annotations
import math
from typing import Dict, Any, Optional, TYPE_CHECKING
from .algorithm import Algorithm
from .foresight_config import ForesightConfig, Constraint
from .power_allocator import ForesightPowerAllocator
from ..drivetrain.drive_powers import DrivePowers
from ..localization.motion_state import MotionState
from ..math.pose import Pose
from ..math.twist import Twist
from ..math.vector2d import Vector2D
from ..curves.curve import Curve
from ..paths.path_tracker import PathTracker
from ..utils.angle import Angle
from ..utils.helpers import solve_quadratic
from ..utils.pair import Pair
from ..utils.timer import Timer, TimeUnit

if TYPE_CHECKING:
    from ..drivetrain.drivetrain import Drivetrain


class Foresight(Algorithm):
    """
    Предиктивный алгоритм Foresight (com.pedropathing.algorithm.Foresight).
    Моделирует динамику торможения и наката (back-EMF, квадратичное и линейное сопротивление),
    проецирует состояние робота вперед во времени и решает обратную кинематическую задачу.
    """

    def __init__(self, config: ForesightConfig):
        self.config = config
        self.allocator = ForesightPowerAllocator(config)
        self._natural_deceleration = Vector2D.cartesian(
            config.naturalForwardDeceleration.get(), config.naturalStrafeDeceleration.get()
        )

        self._closest_t: float = 0.0
        self._projected_closest_t: float = 0.0
        self._coast_closest_t: float = 0.0
        self._curvature: float = 0.0
        self._curve_completion: float = 0.0
        self._remaining_distance: float = 0.0
        self._tangential_speed: float = 0.0

        self._closest_pose: Pose = Pose.zero()
        self._closest_tangent: Vector2D = Vector2D.i_hat()
        self._closest_normal: Vector2D = Vector2D.j_hat()

        self._timer = Timer()
        self._reset_timer: bool = True
        self._heading_error: float = 0.0
        self._translational_error: float = 0.0
        self._target_velocity: float = 0.0
        self._busy: bool = False
        self._is_braking: bool = False

        self._tracker: Optional[PathTracker] = None
        self._current_state: Optional[MotionState] = None
        self._debug: Dict[str, Any] = {}

    def calculate_path(
        self,
        drivetrain: 'Drivetrain',
        path_tracker: PathTracker,
        state: MotionState,
        delta_time: float,
    ) -> DrivePowers:
        self._tracker = path_tracker
        self._current_state = state
        curve = path_tracker.current().curve

        self._closest_t = curve.closest_parameter(state.pose.to_vector2d(), self._closest_t)

        if self.parametric_condition():
            self._closest_t = 1.0
            target_heading = path_tracker.current().heading(self._closest_t)
            self._closest_pose = curve.get(self._closest_t).to_pose(target_heading)

            if path_tracker.remaining_paths() > 1:
                path_tracker.advance()
                self.reset()
                return self.calculate_path(drivetrain, path_tracker, state, delta_time)

            path_tracker.advance()
            self.reset()
            return DrivePowers.zero()
        else:
            target_heading = path_tracker.current().heading(self._closest_t)
            self._closest_pose = curve.get(self._closest_t).to_pose(target_heading)
            self._curvature = curve.curvature(self._closest_t)
            self._remaining_distance = curve.remaining_distance(self._closest_t)
            c_len = curve.length()
            self._curve_completion = 1.0 - (self._remaining_distance / c_len) if c_len > 1e-9 else 1.0
            self._closest_tangent = curve.tangent(self._closest_t)
            self._closest_normal = curve.left_normal(self._closest_t)
            self._tangential_speed = state.velocity.to_vector2d().dot(self._closest_tangent)
            self._translational_error = state.pose.distance(self._closest_pose)
            self._heading_error = Angle.error_deg(state.pose.heading, target_heading)

        brake_disp = self.get_brake_displacement(state.twist, state.pose.heading)
        projected_pose = state.pose.plus(brake_disp)
        self._projected_closest_t = curve.closest_parameter(projected_pose.to_vector2d(), self._projected_closest_t)

        target_heading = self._closest_pose.heading
        projected_target_heading = path_tracker.current().heading(self._projected_closest_t)
        projected_tangent = curve.tangent(self._projected_closest_t)
        projected_target_pos = curve.get(self._projected_closest_t)
        projected_normal = curve.left_normal(self._projected_closest_t)

        projected_remaining_dist = curve.remaining_distance(self._projected_closest_t)
        if projected_remaining_dist <= 0.01:
            projected_remaining_dist = projected_tangent.dot(projected_target_pos.minus(projected_pose.to_vector2d()))

        angle_to_tangent = math.degrees(projected_tangent.theta()) - projected_pose.heading

        velocity_to_brake_in_time = self.get_velocity_to_brake_in_time(
            projected_remaining_dist, projected_tangent, projected_pose.heading
        )
        self._is_braking = velocity_to_brake_in_time <= 0.0 or projected_remaining_dist <= 0.0

        if self._is_braking and path_tracker.remaining_paths() > 1 and self.config.pathSkip.get():
            path_tracker.advance()
            self.reset()
            return self.calculate_path(drivetrain, path_tracker, state, delta_time)

        head_err = Angle.error_deg(projected_pose.heading, projected_target_heading)
        cur_head_err = Angle.error_deg(state.pose.heading, target_heading)

        total_heading_power = self.config.headingFeedback.get().calculate(0.0, head_err)
        heading_feedback_power = self.config.headingFeedback.get().calculate(0.0, cur_head_err)

        if abs(total_heading_power) <= 1e-3:
            heading_feedback_power = 0.0
            heading_feedforward_power = 0.0
        elif total_heading_power * heading_feedback_power < 0.0:
            heading_feedforward_power = total_heading_power
            heading_feedback_power = 0.0
        elif abs(heading_feedback_power) >= abs(total_heading_power):
            heading_feedforward_power = 0.0
            heading_feedback_power = total_heading_power
        else:
            heading_feedforward_power = total_heading_power - heading_feedback_power

        heading_feedforward_power += self.config.headingStaticFF.get().calculate(0.0, Angle.turn_direction(head_err))

        drive_scalar = self.drive(
            self._is_braking and self.config.brakeAtEnd.get(),
            velocity_to_brake_in_time,
            delta_time,
            angle_to_tangent,
            self._tangential_speed,
            state,
            curve,
            drivetrain,
        )
        drive_vec = projected_tangent.times(drive_scalar)

        trans_res = self._translational_correction(projected_pose, projected_target_pos, projected_normal)
        translational_error = trans_res.first
        translational_vec = trans_res.second

        at_parametric_start = self._projected_closest_t <= self.config.parametricTConstraint.get()

        if at_parametric_start:
            disp_to_start = curve.start_point().minus(projected_pose.to_vector2d())
            tangent_disp_to_start = disp_to_start.dot(self._closest_tangent)
            is_before_path = tangent_disp_to_start > 1.0 and translational_error > self.config.translationalDeviationTolerance.get()
            is_heading_before = abs(head_err) > self.config.headingDeviationTolerance.get()

            if is_before_path and self.config.cosineScale.get() and translational_error > 1e-9:
                drive_vec = drive_vec.times(tangent_disp_to_start / translational_error)

            if is_heading_before and self.config.cosineScale.get():
                drive_vec = drive_vec.times(self.allocator.get_drive_scalar(0.0, head_err))
        else:
            trans_tol = 2.0 * self.config.translationalDeviationTolerance.get()
            head_tol = 2.0 * self.config.headingDeviationTolerance.get()
            if (abs(head_err) > head_tol or abs(translational_error) > trans_tol) and self.config.cosineScale.get():
                drive_vec = drive_vec.times(self.allocator.get_drive_scalar(translational_error, head_err))

        self._is_braking = self._is_braking and self.config.brakeAtEnd.get()

        drive_powers = self.allocator.allocate_powers(
            drivetrain,
            state,
            Vector2D.zero(),
            heading_feedforward_power,
            translational_vec,
            drive_vec,
            heading_feedback_power,
            translational_error,
            head_err,
        )

        self._debug = self.debug_data()
        return drive_powers

    def calculate_hold(
        self,
        drivetrain: 'Drivetrain',
        target: Pose,
        state: MotionState,
        use_scaling: bool,
        delta_time: float,
    ) -> DrivePowers:
        self._tracker = None
        self._current_state = state
        self._closest_t = 1.0
        self._is_braking = False

        if self._reset_timer:
            self._timer.reset()
            self._reset_timer = False

        self._closest_pose = target
        projected_pose = state.pose.plus(self.get_brake_displacement(state.twist, state.pose.heading))
        heading_correction = self._heading_feedback(projected_pose.heading, target.heading).second
        self._heading_error = Angle.error_deg(state.pose.heading, target.heading)

        displacement = target.minus(projected_pose).to_vector2d()
        dist = displacement.magnitude()

        self._translational_error = target.distance(state.pose)
        translational = Vector2D.zero()

        if dist < 1e-3:
            self._tangential_speed = 0.0
            self._closest_tangent = Vector2D.zero()
            self._closest_normal = self._closest_tangent
        else:
            self._closest_tangent = displacement.div(dist)
            self._tangential_speed = self._closest_tangent.dot(state.velocity.to_vector2d())
            trans_res = self._translational_correction(projected_pose, target.to_vector2d(), self._closest_tangent)
            translational = trans_res.second
            self._closest_normal = self._closest_tangent

        if self._busy and (self.timeout_condition() or (self.heading_condition() and self.translational_condition() and self.velocity_condition())):
            self._busy = False

        if use_scaling:
            t_scale = self.config.holdPointTranslationalScaling.get()
            h_scale = self.config.holdPointHeadingScaling.get()
            translational = translational.times(t_scale)
            heading_correction *= h_scale

        drive_powers = self.allocator.get_drive_powers(translational, state, heading_correction)
        self._debug = self.debug_data()
        return drive_powers

    def get_brake_displacement(self, twist: Twist, heading: float) -> Pose:
        linear_twist = twist.to_vector2d()
        quad_mat = self.config.quadraticBrakeCoefficients.get()
        lin_mat = self.config.linearBrakeCoefficients.get()
        head_coeffs = self.config.headingBrakeCoefficients.get()

        quadratic = linear_twist.hadamard_product(linear_twist.abs()).transform(quad_mat)
        linear = linear_twist.transform(lin_mat)

        heading_disp = (
            twist.omega * abs(twist.omega) * head_coeffs.y
            + twist.omega * head_coeffs.x
        )
        body_disp = quadratic.plus(linear)
        world_pose = Pose(0.0, 0.0, heading).exp(Twist(body_disp.x, body_disp.y, heading_disp))
        return Pose(world_pose.x, world_pose.y, heading_disp)

    def get_coast_displacement(self, twist: Twist, heading: float) -> Pose:
        linear_twist = twist.to_vector2d()
        body_disp = (
            linear_twist.hadamard_product(linear_twist.abs())
            .times(0.5)
            .element_division(self._natural_deceleration)
        )
        head_coeffs = self.config.headingBrakeCoefficients.get()
        heading_disp = (
            twist.omega * abs(twist.omega) * head_coeffs.y
            + twist.omega * head_coeffs.x
        )
        world_pose = Pose(0.0, 0.0, heading).exp(Twist(body_disp.x, body_disp.y, heading_disp))
        return Pose(world_pose.x, world_pose.y, heading_disp)

    def get_velocity_to_brake_in_time(self, distance_remaining: float, closest_tangent: Vector2D, heading: float) -> float:
        t = closest_tangent.to_body_frame(heading).abs()
        t2 = t.hadamard_product(t)
        t3 = t2.hadamard_product(t)

        quad_mat = self.config.quadraticBrakeCoefficients.get()
        lin_mat = self.config.linearBrakeCoefficients.get()

        k1 = quad_mat.get(0, 0) * t3.x + quad_mat.get(1, 1) * t3.y
        k2 = lin_mat.get(0, 0) * t2.x + lin_mat.get(1, 1) * t2.y

        c = -abs(distance_remaining) / self.config.brakeAggression.get()
        sol1, sol2 = solve_quadratic(k1, k2, c)
        best = max(sol1, sol2)
        return best * math.copysign(1.0, distance_remaining)

    def _heading_feedback(self, current_heading: float, target_heading: float) -> Pair[float, float]:
        heading_err = Angle.error_deg(current_heading, target_heading)
        fb = self.config.headingFeedback.get().calculate(0.0, heading_err)
        ff = self.config.headingStaticFF.get().calculate(0.0, Angle.turn_direction(heading_err))
        return Pair.of(heading_err, fb + ff)

    def drive(
        self,
        is_braking: bool,
        profiled_target_velocity: float,
        delta_time: float,
        angle_to_tangent: float,
        tangential_vel: float,
        state: MotionState,
        curve: Curve,
        drivetrain: 'Drivetrain',
    ) -> float:
        max_achievable = drivetrain.interpolate_velocity(
            self.config.maxAchievableForwardVelocity.get(),
            self.config.maxAchievableStrafeVelocity.get(),
            angle_to_tangent,
        )
        self._target_velocity = min(profiled_target_velocity, max_achievable)

        if not is_braking:
            return self.coast(
                tangential_vel, delta_time, max_achievable, state, curve, angle_to_tangent, drivetrain
            )
        return self.config.brake.get().calculate(self._target_velocity, 0.0)

    def coast(
        self,
        tangential_vel: float,
        delta_time: float,
        max_achievable_velocity: float,
        state: MotionState,
        curve: Curve,
        theta: float,
        drivetrain: 'Drivetrain',
    ) -> float:
        max_accel = self.config.maxAccelerationConstraint.get()
        max_vel = self.config.maxVelocityConstraint.get()
        max_decel = self.config.maxDecelerationConstraint.get()
        coast_down_vel = self.config.coastDownToVelocity.get()
        max_path_spd = self.config.maxPathSpeed.get()
        max_decel_scale = self.config.maxDecelerationScale.get()

        if max_decel_scale != Constraint.NONE:
            nat_decel = drivetrain.interpolate_acceleration(
                self.config.naturalForwardDeceleration.get(),
                self.config.naturalStrafeDeceleration.get(),
                theta,
            )
            max_decel = min(max_decel_scale * nat_decel, max_decel)

        target_vel = max_achievable_velocity

        if max_path_spd != Constraint.NONE:
            target_vel = min(target_vel, max_path_spd * max_achievable_velocity)

        if max_vel != Constraint.NONE:
            target_vel = min(target_vel, max_vel)

        if max_accel != Constraint.NONE:
            target_vel = min(target_vel, tangential_vel + max_accel * delta_time)

        feedforward_velocity = target_vel

        if max_decel != Constraint.NONE:
            projected = state.pose.plus(self.get_coast_displacement(state.twist, state.pose.heading))
            projected_t = curve.closest_parameter(projected.to_vector2d(), self._coast_closest_t)
            projected_tangent = curve.tangent(projected_t)
            projected_remaining_dist = curve.remaining_distance(projected_t)
            if projected_remaining_dist <= 0.01:
                projected_remaining_dist = projected_tangent.dot(curve.get(projected_t).minus(projected.to_vector2d()))

            discrim = coast_down_vel * coast_down_vel + 2.0 * max_decel * projected_remaining_dist
            excess_vel = self._excess_vel_after_coast(projected_remaining_dist, theta, drivetrain)
            velocity_momentum_cannot_provide = max(0.0, coast_down_vel - excess_vel)
            velocity_needed_to_coast_in_time = math.sqrt(abs(discrim)) * math.copysign(1.0, discrim)
            target_vel = min(target_vel, velocity_needed_to_coast_in_time)
            feedforward_velocity = min(feedforward_velocity, velocity_momentum_cannot_provide)

        if target_vel >= max_achievable_velocity:
            self._target_velocity = max_achievable_velocity
            return 1.0

        error = max(0.0, target_vel)
        self._target_velocity = target_vel
        return max(self.config.coast.get().calculate(feedforward_velocity, error), 0.0)

    def _translational_correction(
        self, current_pose: Pose, target_pos: Vector2D, closest_normal: Vector2D
    ) -> Pair[float, Vector2D]:
        displacement = target_pos.minus(current_pose.to_vector2d()).project_onto(closest_normal)
        translational_error = displacement.magnitude()
        if translational_error < self.config.minCorrectionDistance.get():
            return Pair.of(0.0, Vector2D.zero())

        body_frame_error = displacement.to_body_frame(current_pose.heading)
        fwd_corr = self.config.forwardTranslational.get().calculate(0.0, body_frame_error.x)
        strafe_corr = self.config.strafeTranslational.get().calculate(0.0, body_frame_error.y)

        out_vec = (
            Vector2D.cartesian(fwd_corr, strafe_corr)
            .project_onto(body_frame_error)
            .to_world_frame(current_pose.heading)
        )
        return Pair.of(translational_error, out_vec)

    def _excess_vel_after_coast(self, remaining_distance: float, theta: float, drivetrain: 'Drivetrain') -> float:
        nat_decel = drivetrain.interpolate_acceleration(
            self.config.naturalForwardDeceleration.get(),
            self.config.naturalStrafeDeceleration.get(),
            theta,
        )
        excess_velocity_squared = -2.0 * nat_decel * remaining_distance
        return math.copysign(1.0, excess_velocity_squared) * math.sqrt(abs(excess_velocity_squared))

    def heading_error(self) -> float:
        return self._heading_error

    def translational_error(self) -> float:
        return self._translational_error

    def velocity_condition(self) -> bool:
        return abs(self._tangential_speed) < self.config.velocityConstraint.get()

    def translational_condition(self) -> bool:
        return abs(self._translational_error) < self.config.translationalConstraint.get()

    def heading_condition(self) -> bool:
        return abs(self._heading_error) < self.config.headingConstraint.get()

    def parametric_condition(self) -> bool:
        return self._closest_t >= (1.0 - self.config.parametricTConstraint.get())

    def timeout_condition(self) -> bool:
        return not self._reset_timer and self._timer.get(TimeUnit.MILLISECONDS) > self.config.timeoutConstraint.get()

    def target_velocity(self) -> float:
        return self._target_velocity

    def completion(self) -> float:
        if self._tracker is None:
            return 1.0
        return self._tracker.path().curve.path_completion(self._closest_t)

    def closest_pose(self) -> Pose:
        return self._closest_pose

    def closest_tangent(self) -> Vector2D:
        return self._closest_tangent

    def closest_normal(self) -> Vector2D:
        return self._closest_normal

    def curvature(self) -> float:
        return self._curvature

    def remaining_distance(self) -> float:
        return self._remaining_distance

    def parametric_completion(self) -> float:
        return self._closest_t

    def at_parametric_end(self) -> bool:
        return self.parametric_condition()

    def reset(self) -> None:
        self._timer.reset()
        self._reset_timer = True
        self._busy = True
        self._closest_t = 0.0
        self._projected_closest_t = 0.0
        self._coast_closest_t = 0.0
        self._tracker = None
        self._is_braking = False

        self.config.forwardTranslational.get().reset()
        self.config.strafeTranslational.get().reset()
        self.config.headingFeedback.get().reset()
        self.config.headingStaticFF.get().reset()
        self.config.brake.get().reset()
        self.config.coast.get().reset()

    def is_busy(self) -> bool:
        return self._busy

    def debug_data(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        if self._current_state is not None:
            data["pose"] = self._current_state.pose
            data["velocity"] = self._current_state.velocity
            data["twist"] = self._current_state.twist
        data["translationalError"] = self._translational_error
        data["headingError"] = self._heading_error
        data["tangentialSpeed"] = self._tangential_speed
        data["closestT"] = self._closest_t
        data["projectedClosestT"] = self._projected_closest_t
        data["remainingDistance"] = self._remaining_distance
        data["curveCompletion"] = self._curve_completion
        data["normalFeedforward"] = self.allocator.get_normal_feedforward_vector()
        data["headingFeedforward"] = self.allocator.get_heading_feedforward()
        data["translationalVector"] = self.allocator.get_translational_vector()
        data["driveVector"] = self.allocator.get_drive_vector()
        data["headingPower"] = self.allocator.get_heading_power()
        return data

    def is_braking(self) -> bool:
        return self._is_braking

    def debug(self) -> Dict[str, Any]:
        return self._debug

    def calculate(
        self,
        target_or_tracker: Any,
        state: MotionState,
        drivetrain: Optional['Drivetrain'] = None,
        delta_time: float = 0.02,
        use_scaling: bool = True,
    ) -> DrivePowers:
        """
        Универсальный метод расчета управляющих воздействий.
        Поддерживает PathTracker, Path или Pose (режим удержания).
        """
        if drivetrain is None:
            from ..drivetrain.mecanum import MecanumDrivetrain
            drivetrain = MecanumDrivetrain()

        if isinstance(target_or_tracker, PathTracker):
            return self.calculate_path(drivetrain, target_or_tracker, state, delta_time)
        elif isinstance(target_or_tracker, Pose):
            return self.calculate_hold(drivetrain, target_or_tracker, state, use_scaling, delta_time)
        elif hasattr(target_or_tracker, "get_segments"):
            tracker = PathTracker(target_or_tracker)
            return self.calculate_path(drivetrain, tracker, state, delta_time)
        else:
            raise TypeError(f"Unknown target for calculate: {type(target_or_tracker)}")

    # CamelCase aliases
    calculatePath = calculate_path
    calculateHold = calculate_hold
    getBrakeDisplacement = get_brake_displacement
    getCoastDisplacement = get_coast_displacement
    getVelocityToBrakeInTime = get_velocity_to_brake_in_time
    headingError = heading_error
    translationalError = translational_error
    velocityCondition = velocity_condition
    translationalCondition = translational_condition
    headingCondition = heading_condition
    parametricCondition = parametric_condition
    timeoutCondition = timeout_condition
    targetVelocity = target_velocity
    isBraking = is_braking
    debugData = debug_data
