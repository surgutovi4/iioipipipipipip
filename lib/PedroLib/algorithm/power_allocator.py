from __future__ import annotations
import math
from typing import List, TYPE_CHECKING
from .foresight_config import ForesightConfig
from ..drivetrain.drive_powers import DrivePowers
from ..localization.motion_state import MotionState
from ..math.vector2d import Vector2D
from ..utils.control import Control
from ..utils.pair import Pair

if TYPE_CHECKING:
    from ..drivetrain.drivetrain import Drivetrain


class ForesightPowerAllocator:
    """
    Нелинейный распределитель мощностей с динамической приоритезацией векторов управления.
    Полная эквивалентность com.pedropathing.algorithm.ForesightPowerAllocator.
    """

    def __init__(self, config: ForesightConfig):
        self.config = config
        self._vectors: List[Pair[Vector2D, bool]] = []
        self._normal_feedforward_vector: Vector2D = Vector2D.zero()
        self._heading_feedforward: float = 0.0
        self._translational_vector: Vector2D = Vector2D.zero()
        self._drive_vector: Vector2D = Vector2D.zero()
        self._heading_power: float = 0.0

    def allocate_powers(
        self,
        drivetrain: 'Drivetrain',
        state: MotionState,
        normal_feedforward_vector: Vector2D,
        heading_feedforward: float,
        translational_vector: Vector2D,
        drive_vector: Vector2D,
        heading_power: float,
        translational_error: float,
        heading_error: float,
    ) -> DrivePowers:
        self._normal_feedforward_vector = normal_feedforward_vector
        self._heading_feedforward = heading_feedforward
        self._translational_vector = translational_vector
        self._drive_vector = drive_vector
        self._heading_power = heading_power

        translational_priority = abs(translational_error) > self.config.translationalDeviationTolerance.get()
        heading_priority = abs(heading_error) > self.config.headingDeviationTolerance.get()

        ratio = self.config.headingDriveRatio.get()
        heading_feedforward += heading_power * ratio
        heading_power *= (1.0 - ratio)

        robot_heading = state.pose.heading

        if translational_priority and heading_priority:
            self._vectors = [
                Pair.of(normal_feedforward_vector, False),
                Pair.of(Vector2D.polar(heading_feedforward, robot_heading), True),
                Pair.of(translational_vector, False),
                Pair.of(Vector2D.polar(heading_power, robot_heading), True),
                Pair.of(drive_vector, False),
            ]
        elif heading_priority:
            self._vectors = [
                Pair.of(normal_feedforward_vector, False),
                Pair.of(Vector2D.polar(heading_feedforward, robot_heading), True),
                Pair.of(Vector2D.polar(heading_power, robot_heading), True),
                Pair.of(translational_vector, False),
                Pair.of(drive_vector, False),
            ]
        else:
            self._vectors = [
                Pair.of(normal_feedforward_vector, False),
                Pair.of(Vector2D.polar(heading_feedforward, robot_heading), True),
                Pair.of(translational_vector, False),
                Pair.of(drive_vector, False),
                Pair.of(Vector2D.polar(heading_power, robot_heading), True),
            ]

        clamped = self._clamp_powers(drivetrain, self._vectors, state)
        return self.get_drive_powers(clamped.first, state, clamped.second)

    def _clamp_powers(
        self,
        drivetrain: 'Drivetrain',
        powers: List[Pair[Vector2D, bool]],
        state: MotionState,
    ) -> Pair[Vector2D, float]:
        pathing = Vector2D.zero()
        heading = 0.0

        for power in powers:
            is_angular = power.second

            if is_angular:
                heading_vector = power.first
                delta_heading = heading_vector.dot(Vector2D.polar(1.0, state.pose.heading))
                scaling_factor = self.max_scaling(pathing, heading, Vector2D.zero(), delta_heading, state, drivetrain)
                heading += scaling_factor * delta_heading
            else:
                vector = power.first
                scaling_factor = self.max_scaling(pathing, heading, vector, 0.0, state, drivetrain)
                scaled = vector.times(scaling_factor)
                pathing = pathing.plus(scaled)

        return Pair.of(pathing, heading)

    def get_drive_powers(self, field_relative_drive_power: Vector2D, state: MotionState, heading_power: float) -> DrivePowers:
        robot_frame_drive_power = field_relative_drive_power.rotate(-state.pose.heading)

        max_braking = self.config.maxBrakingPower.get()
        forward = Control.clamp_braking_power(robot_frame_drive_power.x, state.twist.vx, max_braking)
        strafe = Control.clamp_braking_power(robot_frame_drive_power.y, state.twist.vy, max_braking)

        return DrivePowers(forward, strafe, heading_power)

    def max_scaling(
        self,
        translation: Vector2D,
        heading: float,
        delta_translation: Vector2D,
        delta_heading: float,
        state: MotionState,
        drivetrain: 'Drivetrain',
    ) -> float:
        current = self.get_drive_powers(translation, state, heading)
        delta = self.get_drive_powers(delta_translation, state, delta_heading)
        return drivetrain.max_scaling(current, delta)

    def get_drive_scalar(self, normal_error: float, heading_error: float) -> float:
        track_deviation_scale = Control.cosine_scale(normal_error, self.config.translationalDeviationTolerance.get())
        heading_scale = Control.cosine_scale(heading_error, self.config.headingDeviationTolerance.get())
        return track_deviation_scale * heading_scale

    def debug_string(self) -> str:
        lines = ["Vectors {"]
        for v in self._vectors:
            lines.append(f"    {'Angular: ' if v.second else 'Translational: '}{v.first}")
        lines.append("}")
        return "\n".join(lines)

    def get_heading_feedforward(self) -> float:
        return self._heading_feedforward

    def get_heading_power(self) -> float:
        return self._heading_power

    def get_drive_vector(self) -> Vector2D:
        return self._drive_vector

    def get_normal_feedforward_vector(self) -> Vector2D:
        return self._normal_feedforward_vector

    def get_vectors(self) -> List[Pair[Vector2D, bool]]:
        return list(self._vectors)

    def get_translational_vector(self) -> Vector2D:
        return self._translational_vector

    # CamelCase aliases
    allocatePowers = allocate_powers
    clampPowers = _clamp_powers
    getDrivePowers = get_drive_powers
    maxScaling = max_scaling
    getDriveScalar = get_drive_scalar
    debugString = debug_string
    getHeadingFeedforward = get_heading_feedforward
    getHeadingPower = get_heading_power
    getDriveVector = get_drive_vector
    getNormalFeedforwardVector = get_normal_feedforward_vector
    getVectors = get_vectors
    getTranslationalVector = get_translational_vector
