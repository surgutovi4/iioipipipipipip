from __future__ import annotations
import math
import time
from typing import Optional, Dict, Any, Tuple
from .localizer import Localizer
from .motion_state import MotionState
from ..math.pose import Pose
from ..math.twist import Twist
from ..math.velocity import Velocity
from ..math.vector import Vector
from ..math.matrix import Matrix
from ..utils.angle import Angle


class KalmanState:
    def __init__(
        self,
        pose: Pose,
        velocity: Velocity,
        relative_transform: Pose,
        covariance: Matrix,
        remainder_transform: Optional[Pose] = None,
        upper_key: Optional[int] = None,
    ):
        self.pose = pose
        self.velocity = velocity
        self.relative_transform = relative_transform
        self.covariance = covariance
        self.remainder_transform = remainder_transform
        self.upper_key = upper_key


class FusionLocalizer(Localizer):
    """
    Расширенный фильтр Калмана (EKF) с перемоткой истории наблюдений (history rewind)
    и экспоненциальной интерполяцией в алгебре Ли SE(2).
    Полная эквивалентность com.pedropathing.localization.FusionLocalizer.
    """

    EPSILON: float = 1e-6

    def __init__(
        self,
        dead_reckoning: Optional[Localizer] = None,
        initial_covariance: Optional[Pose] = None,
        process_variance: Optional[Pose] = None,
        measurement_variance: Optional[Pose] = None,
        buffer_size: int = 150,
    ):
        if dead_reckoning is None:
            from .pinpoint_localizer import PinpointLocalizer
            dead_reckoning = PinpointLocalizer()

        self.dead_reckoning = dead_reckoning
        self._motion_state = MotionState.zero()
        self._current_raw_pose = Pose.zero()
        self._current_relative_transform = Pose.zero()

        init_cov = initial_covariance if initial_covariance is not None else Pose(0.1, 0.1, 0.01)
        proc_var = process_variance if process_variance is not None else Pose(0.005, 0.005, 0.001)
        meas_var = measurement_variance if measurement_variance is not None else Pose(0.05, 0.05, 0.005)

        self._P = Matrix.diag([
            max(init_cov.x, self.EPSILON),
            max(init_cov.y, self.EPSILON),
            max(init_cov.heading, self.EPSILON),
        ])
        self._Q = Matrix.diag([
            max(proc_var.x, self.EPSILON),
            max(proc_var.y, self.EPSILON),
            max(proc_var.heading, self.EPSILON),
        ])
        self._R = Matrix.diag([
            max(meas_var.x, self.EPSILON),
            max(meas_var.y, self.EPSILON),
            max(meas_var.heading, self.EPSILON),
        ])

        self._buffer_size = buffer_size
        self._last_update_time = -1
        self._history: Dict[int, KalmanState] = {}
        self._history[0] = KalmanState(Pose.zero(), Velocity.zero(), self._current_raw_pose, self._P)

    def state(self) -> MotionState:
        return self._motion_state

    def update(self) -> None:
        self.dead_reckoning.update()
        now = time.perf_counter_ns()
        dt = 0.0 if self._last_update_time < 0 else (now - self._last_update_time) / 1e9
        self._last_update_time = now

        current_velocity = self.dead_reckoning.velocity()
        raw_pose = self.dead_reckoning.pose()
        self._current_relative_transform = self._current_raw_pose.invert().compose(raw_pose)

        self._P = self._update_covariance(self._P, self._motion_state.pose(), current_velocity, dt)
        current_position = self._motion_state.pose().compose(self._current_relative_transform)
        self._current_raw_pose = raw_pose
        self._motion_state = MotionState.of_velocity(current_position, current_velocity)

        self._history[now] = KalmanState(current_position, current_velocity, self._current_relative_transform, self._P)
        if len(self._history) > self._buffer_size:
            oldest_key = min(self._history.keys())
            del self._history[oldest_key]

    def reset(self) -> None:
        self.dead_reckoning.reset()

    def _update_covariance(self, P: Matrix, pose: Pose, velocity: Velocity, dt: float) -> Matrix:
        twist = velocity.to_twist(pose.heading)
        dist = twist.to_vector().abs().times(dt)
        q_diag = Vector(self._Q.get_diagonal())
        body_q = Matrix.diag(dist.hadamard(q_diag).elements())
        rotation = Matrix.rotation_transform(pose.heading)
        world_q = rotation.times(body_q).times(rotation.transpose())
        P = P.plus(world_q).clamp_diagonals(self.EPSILON)
        return P

    def add_measurement(
        self,
        measured_pose: Pose,
        timestamp: int,
        measurement_variance: Optional[Pose] = None,
    ) -> None:
        meas_r = (
            self._R
            if measurement_variance is None
            else Matrix.diag([
                max(measurement_variance.x, self.EPSILON),
                max(measurement_variance.y, self.EPSILON),
                max(measurement_variance.heading, self.EPSILON),
            ]).clamp_diagonals(self.EPSILON)
        )

        if not self._history:
            return

        sorted_keys = sorted(self._history.keys())
        first_key = sorted_keys[0]
        last_key = sorted_keys[-1]

        if timestamp < first_key or timestamp > last_key:
            return

        interpolated_data = self._interpolate(timestamp)
        if interpolated_data is None:
            interpolated_data = KalmanState(
                self._motion_state.pose(), self._motion_state.velocity(), self._current_relative_transform, self._P
            )

        past_pose = interpolated_data.pose if interpolated_data.pose is not None else self.pose()

        meas_x = not math.isnan(measured_pose.x)
        meas_y = not math.isnan(measured_pose.y)
        meas_h = not math.isnan(measured_pose.heading)

        innovation = Vector(
            measured_pose.x - past_pose.x if meas_x else 0.0,
            measured_pose.y - past_pose.y if meas_y else 0.0,
            Angle.normalize_signed(measured_pose.heading - past_pose.heading) if meas_h else 0.0,
        )

        mask = Matrix.diag([1.0 if meas_x else 0.0, 1.0 if meas_y else 0.0, 1.0 if meas_h else 0.0])
        P_m = interpolated_data.covariance
        S = P_m.plus(meas_r)
        S_inv = S.invert()

        K = P_m.times(S_inv)

        if interpolated_data.upper_key is not None and interpolated_data.upper_key in self._history:
            upper_entry = self._history[interpolated_data.upper_key]
            self._history[interpolated_data.upper_key] = KalmanState(
                upper_entry.pose,
                upper_entry.velocity,
                interpolated_data.remainder_transform if interpolated_data.remainder_transform is not None else upper_entry.relative_transform,
                upper_entry.covariance,
            )

        K = mask.times(K)
        innovation = mask.times(innovation)

        Ky = K.times(innovation)
        updated_past = Pose(
            past_pose.x + Ky.get(0),
            past_pose.y + Ky.get(1),
            Angle.normalize(past_pose.heading + Ky.get(2)),
        )

        # Joseph-form covariance update
        I = Matrix.identity(3)
        IK = I.minus(K)
        cov = (
            IK.times(P_m)
            .times(IK.transpose())
            .plus(K.times(meas_r).times(K.transpose()))
            .clamp_diagonals(self.EPSILON)
        )

        self._history[timestamp] = KalmanState(
            updated_past, interpolated_data.velocity, interpolated_data.relative_transform, cov
        )

        # Forward propagate pose + covariance back to current time
        prev_time = timestamp
        prev_pose = updated_past

        for t in sorted(k for k in self._history.keys() if k > timestamp):
            entry = self._history[t]
            vel = entry.velocity if entry.velocity is not None else self.velocity()
            dt = (t - prev_time) / 1e9
            rel_trans = entry.relative_transform
            cov = self._update_covariance(cov, prev_pose, vel, dt)
            prev_pose = prev_pose.compose(rel_trans)
            self._history[t] = KalmanState(prev_pose, vel, rel_trans, cov)
            prev_time = t

        last_entry = self._history[sorted(self._history.keys())[-1]]
        self._motion_state = MotionState.of_velocity(last_entry.pose, self._motion_state.velocity())
        self._P = last_entry.covariance

    def _interpolate(self, timestamp: int) -> Optional[KalmanState]:
        sorted_keys = sorted(self._history.keys())
        lower_keys = [k for k in sorted_keys if k <= timestamp]
        upper_keys = [k for k in sorted_keys if k >= timestamp]

        if not lower_keys or not upper_keys:
            return None

        lower_key = lower_keys[-1]
        upper_key = upper_keys[0]

        if lower_key == upper_key:
            return self._history[lower_key]

        lower = self._history[lower_key]
        upper = self._history[upper_key]

        ratio = float(timestamp - lower_key) / float(upper_key - lower_key)

        lower_vel = lower.velocity
        upper_vel = upper.velocity
        interpol_vel = lower_vel.plus(upper_vel.minus(lower_vel).scale(ratio))
        interpol_pose = Pose.interpolate(lower.pose, upper.pose, ratio)

        to_measurement = self.interpolate_transform(Pose.zero(), upper.relative_transform, ratio)
        remainder = to_measurement.invert().compose(upper.relative_transform)

        return KalmanState(
            interpol_pose,
            interpol_vel,
            to_measurement,
            lower.covariance,
            remainder_transform=remainder,
            upper_key=upper_key,
        )

    @staticmethod
    def interpolate_transform(a: Pose, b: Pose, ratio: float) -> Pose:
        delta = Twist.riemannian_log(a, b).times(ratio)
        return a.compose(Pose.zero().exp(delta))

    def set_start_pose(self, set_start: Pose) -> None:
        self.dead_reckoning.set_pose(set_start)
        self._history.clear()
        self._history[0] = KalmanState(set_start, Velocity.zero(), set_start, self._P)
        self._motion_state = MotionState.of_velocity(set_start, self._motion_state.velocity())
        self._current_raw_pose = set_start

    def set_pose(self, set_pose: Pose) -> None:
        self._motion_state = MotionState.of_velocity(set_pose, self._motion_state.velocity())
        self.dead_reckoning.set_pose(set_pose)
        self._current_raw_pose = set_pose
        self._history.clear()
        self._history[time.perf_counter_ns()] = KalmanState(
            set_pose, self._motion_state.velocity(), Pose.zero(), self._P
        )

    def correct_pose(self, corrected_pose: Pose) -> None:
        shift = corrected_pose.compose(self._motion_state.pose().invert())
        for state in self._history.values():
            state.pose = shift.compose(state.pose)

        self._motion_state = MotionState.of_velocity(corrected_pose, self._motion_state.velocity())
        self.dead_reckoning.set_pose(corrected_pose)
        self._current_raw_pose = corrected_pose

    # CamelCase aliases
    addMeasurement = add_measurement
    setStartPose = set_start_pose
    correctPose = correct_pose
    interpolateTransform = interpolate_transform
