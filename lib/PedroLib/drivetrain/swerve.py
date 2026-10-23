from __future__ import annotations
import math
from enum import Enum
from typing import List, Dict, Any, Optional, Sequence, Union
from .drivetrain import Drivetrain
from .drive_powers import DrivePowers
from .swerve_pod import SwervePod
from ..config.config_var import ConfigVar
from ..math.vector2d import Vector2D
from ..utils.angle import Angle
from ..utils.helpers import clamp, solve_quadratic


class ZeroPowerBehavior(Enum):
    X_LOCK = "X_LOCK"
    IGNORE_ANGLE_CHANGES = "IGNORE_ANGLE_CHANGES"


class SwerveConfig:
    """
    Конфигурация поворотного шасси Swerve (com.pedropathing.revhub.drivetrains.SwerveConfig).
    """

    ZeroPowerBehavior = ZeroPowerBehavior

    def __init__(self):
        self.manualBrakeMode: ConfigVar[bool] = ConfigVar.of(True)
        self.voltageCompensation: ConfigVar[bool] = ConfigVar.of(False)
        self.nominalVoltage: ConfigVar[float] = ConfigVar.of(12.0)
        self.staticFrictionCoefficient: ConfigVar[float] = ConfigVar.of(0.1)
        self.epsilon: ConfigVar[float] = ConfigVar.of(0.05)
        self.zeroPowerBehavior: ConfigVar[ZeroPowerBehavior] = ConfigVar.of(ZeroPowerBehavior.IGNORE_ANGLE_CHANGES)

        # Aliases
        self.manual_brake_mode = self.manualBrakeMode
        self.voltage_compensation = self.voltageCompensation
        self.nominal_voltage = self.nominalVoltage
        self.static_friction_coefficient = self.staticFrictionCoefficient
        self.zero_power_behavior = self.zeroPowerBehavior


class Swerve(Drivetrain):
    """
    Поворотное шасси Swerve Drivetrain.
    Полная эквивалентность com.pedropathing.revhub.drivetrains.Swerve.
    """

    def __init__(
        self,
        pods: Optional[Sequence[SwervePod]] = None,
        config: Optional[SwerveConfig] = None,
        voltage_sensor: Any = None,
        **kwargs: Any,
    ):
        self.config: SwerveConfig = config if config is not None else SwerveConfig()
        if pods is None:
            from .coaxial_pod import CoaxialPod
            self.pods = [
                CoaxialPod(offset_x=-7.0, offset_y=7.0),
                CoaxialPod(offset_x=7.0, offset_y=7.0),
                CoaxialPod(offset_x=-7.0, offset_y=-7.0),
                CoaxialPod(offset_x=7.0, offset_y=-7.0),
            ]
        else:
            self.pods = list(pods)
        self._voltage_sensor = voltage_sensor

        self._last_forward: float = 0.0
        self._last_strafe: float = 0.0
        self._last_rotation: float = 0.0
        self._last_avg_scaling: float = 0.0
        self._power_scaling: float = 1.0

        self.set_zero_power_behavior("FLOAT")

    def stop(self, brake: Optional[bool] = None) -> None:
        do_brake = self.config.manualBrakeMode.get() if brake is None else brake
        if do_brake:
            self.set_zero_power_behavior("BRAKE")
        else:
            self.set_zero_power_behavior("FLOAT")

        for pod in self.pods:
            pod.move(pod.get_angle(), 0.0, True)
            pod.set_to_float()

    def drive(self, powers: DrivePowers, manual: bool = False) -> None:
        if manual and self.config.manualBrakeMode.get():
            self.set_zero_power_behavior("BRAKE")
        else:
            self.set_zero_power_behavior("FLOAT")
        self.apply_drive(powers)

    def apply_drive(self, powers: DrivePowers) -> None:
        forward = powers.forward
        strafe = -powers.strafe
        rotation = -powers.turn

        self._last_forward = forward
        self._last_strafe = strafe
        self._last_rotation = rotation

        eps = self.config.epsilon.get()
        zero_trans = math.hypot(strafe, forward) < eps
        zero_rotation = abs(rotation) < eps

        pod_vectors = self.compute_pod_powers(powers)

        max_magnitude = 1.0
        for i in range(len(pod_vectors)):
            if self.config.voltageCompensation.get():
                pod_vectors[i] = pod_vectors[i].times(self._get_voltage_normalized())
            max_magnitude = max(max_magnitude, pod_vectors[i].magnitude())

        self._power_scaling = 1.0 / max_magnitude

        avg_scaling = 0.0
        for i in range(len(self.pods)):
            current_rad = self.pods[i].get_angle()
            target_rad = self.pods[i].adjust_theta_for_encoder(pod_vectors[i].theta())

            mag = Angle.smallest_difference(current_rad, target_rad)
            direction = Angle.turn_direction(current_rad, target_rad)
            error_rad = -math.pi if mag == math.pi else mag * direction

            avg_scaling += abs(math.cos(error_rad))

        if self.pods:
            avg_scaling /= len(self.pods)
        self._last_avg_scaling = avg_scaling

        ignore_angle = (
            zero_trans
            and zero_rotation
            and self.config.zeroPowerBehavior.get() == ZeroPowerBehavior.IGNORE_ANGLE_CHANGES
        )

        for pod_num in range(len(self.pods)):
            final_vector = pod_vectors[pod_num].times(1.0 / max_magnitude)
            self.pods[pod_num].move(
                final_vector.theta(),
                final_vector.magnitude() * avg_scaling,
                ignore_angle,
            )

    def compute_pod_powers(self, powers: DrivePowers) -> List[Vector2D]:
        forward = powers.forward
        strafe = -powers.strafe
        rotation = -powers.turn

        pod_vectors: List[Vector2D] = []
        trans_mag = clamp(math.hypot(strafe, forward), 0.0, 1.0)
        raw_trans = Vector2D.polar(trans_mag, math.atan2(forward, strafe))

        eps = self.config.epsilon.get()
        zero_trans = raw_trans.magnitude() < eps
        zero_rotation = abs(rotation) < eps

        rotation_scalar = 0.0 if zero_rotation else rotation

        for pod in self.pods:
            translation_vector = Vector2D.zero() if zero_trans else raw_trans
            offset = pod.get_offset()
            rotation_vector = Vector2D.polar(
                rotation_scalar, math.atan2(-offset.x, -offset.y)
            ).rotate(math.pi * 0.5)

            combined = translation_vector.plus(rotation_vector)
            if (
                self.config.zeroPowerBehavior.get() == ZeroPowerBehavior.X_LOCK
                and zero_trans
                and zero_rotation
            ):
                rotation_vector = rotation_vector.rotate(-math.pi * 0.5)
                combined = rotation_vector

            pod_vectors.append(combined)

        return pod_vectors

    def max_scaling(self, current: DrivePowers, delta: DrivePowers) -> float:
        lambda_val = 1.0
        current_powers = self.compute_pod_powers(current)
        delta_powers = self.compute_pod_powers(delta)

        for i in range(len(current_powers)):
            a = current_powers[i]
            b = delta_powers[i]

            quadratic_term = b.magnitude_squared()
            linear_term = 2.0 * a.dot(b)
            constant_term = a.magnitude_squared() - 1.0

            t1, t2 = solve_quadratic(quadratic_term, linear_term, constant_term)

            if 0.0 <= t1 < lambda_val:
                lambda_val = t1
            if 0.0 <= t2 < lambda_val:
                lambda_val = t2

        return clamp(lambda_val, 0.0, 1.0)

    def interpolate_velocity(self, x_radius: float, y_radius: float, theta: float) -> float:
        if abs(x_radius - y_radius) < 0.001:
            return x_radius

        cos_val = math.cos(theta)
        sin_val = math.sin(theta)
        denom = (cos_val * cos_val) / (x_radius * x_radius) + (sin_val * sin_val) / (y_radius * y_radius)
        if denom < 1e-12:
            return 1e9
        return 1.0 / math.sqrt(denom)

    def set_zero_power_behavior(self, behavior: str) -> None:
        for pod in self.pods:
            if behavior == "BRAKE":
                pod.set_to_break()
            else:
                pod.set_to_float()

    def _get_voltage_normalized(self) -> float:
        if self._voltage_sensor is None:
            return 1.0
        v = getattr(self._voltage_sensor, "getVoltage", lambda: 12.0)()
        if v < 1.0:
            return 1.0
        nominal = self.config.nominalVoltage.get()
        mu = self.config.staticFrictionCoefficient.get()
        numerator = nominal - (nominal * mu)
        denominator = v - ((nominal * nominal / v) * mu)
        if abs(denominator) < 1e-6:
            return 1.0
        return numerator / denominator

    def debug(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "forward": self._last_forward,
            "strafe": self._last_strafe,
            "rotation": self._last_rotation,
            "powerScaling": self._power_scaling,
            "averageAngleScaling": self._last_avg_scaling,
        }
        for pod in self.pods:
            data[pod.name()] = pod.debug()
        return data

    # CamelCase aliases
    applyDrive = apply_drive
    computePodPowers = compute_pod_powers
    maxScaling = max_scaling
    interpolateVelocity = interpolate_velocity
    setZeroPowerBehavior = set_zero_power_behavior


# Alias
SwerveDrivetrain = Swerve
