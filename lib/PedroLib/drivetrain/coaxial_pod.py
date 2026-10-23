from __future__ import annotations
import math
from typing import Dict, Any, Optional
from .swerve_pod import SwervePod
from ..config.config_var import ConfigVar
from ..config.validator import Validator
from ..controllers.controller import Controller
from ..controllers.pid import PIDController
from ..math.vector2d import Vector2D
from ..utils.angle import Angle
from ..utils.helpers import clamp


class CoaxialPodConfig:
    """
    Конфигурация коаксиального модуля Swerve (com.pedropathing.revhub.drivetrains.CoaxialPodConfig).
    """

    def __init__(self):
        self.name: ConfigVar[str] = ConfigVar.of("pod")
        self.motorName: ConfigVar[str] = ConfigVar.of("driveMotor")
        self.servoName: ConfigVar[str] = ConfigVar.of("turnServo")
        self.servoEncoderName: ConfigVar[str] = ConfigVar.of("turnEncoder")

        self.turnController: ConfigVar[Controller] = ConfigVar.of(PIDController(kp=1.5, ki=0.0, kd=0.05))
        self.driveDirection: ConfigVar[str] = ConfigVar.of("FORWARD")
        self.servoDirection: ConfigVar[str] = ConfigVar.of("FORWARD")

        self.angleOffsetRad: ConfigVar[float] = ConfigVar.of(0.0)
        self.podOffset: ConfigVar[Vector2D] = ConfigVar.of(Vector2D(100.0, 100.0))

        self.analogMinVoltage: ConfigVar[float] = ConfigVar.of(0.0, Validator.nonnegative())
        self.analogMaxVoltage: ConfigVar[float] = ConfigVar.of(3.3, Validator.nonnegative())
        self.encoderReversed: ConfigVar[bool] = ConfigVar.of(False)

        self.motorCachingThreshold: ConfigVar[float] = ConfigVar.of(0.05, Validator.nonnegative())
        self.servoCachingThreshold: ConfigVar[float] = ConfigVar.of(0.05, Validator.nonnegative())

        # Aliases
        self.motor_name = self.motorName
        self.servo_name = self.servoName
        self.servo_encoder_name = self.servoEncoderName
        self.turn_controller = self.turnController
        self.angle_offset_rad = self.angleOffsetRad
        self.pod_offset = self.podOffset
        self.encoder_reversed = self.encoderReversed


class CoaxialPod(SwervePod):
    """
    Аппаратный коаксиальный поворотный модуль Swerve (com.pedropathing.revhub.drivetrains.CoaxialPod).
    """

    def __init__(
        self,
        config: Optional[CoaxialPodConfig] = None,
        drive_motor: Any = None,
        turn_servo: Any = None,
        turn_encoder: Any = None,
        hardware_map: Any = None,
        offset_x: Optional[float] = None,
        offset_y: Optional[float] = None,
        **kwargs: Any,
    ):
        if config is None:
            config = CoaxialPodConfig()
        if offset_x is not None and offset_y is not None:
            config.podOffset.set(Vector2D(offset_x, offset_y))
        self.config = config
        self._name = config.name.get()

        if hardware_map is not None:
            self._drive_motor = hardware_map.get(config.motorName.get())
            self._turn_servo = hardware_map.get(config.servoName.get())
            self._turn_encoder = hardware_map.get(config.servoEncoderName.get())
        else:
            self._drive_motor = drive_motor
            self._turn_servo = turn_servo
            self._turn_encoder = turn_encoder

        self._last_drive_power: float = 0.0
        self._last_turn_power: float = 0.0
        self.set_motor_to_float()

    def name(self) -> str:
        return self._name

    def get_offset(self) -> Vector2D:
        return self.config.podOffset.get()

    def get_angle(self) -> float:
        return self.get_angle_after_offset_rad()

    def set_servo_power(self, power: float) -> None:
        self._last_turn_power = power
        if self._turn_servo is not None:
            if hasattr(self._turn_servo, "setPower"):
                self._turn_servo.setPower(power)
            elif hasattr(self._turn_servo, "set_power"):
                self._turn_servo.set_power(power)

    def set_motor_power(self, power: float) -> None:
        self._last_drive_power = power
        if self._drive_motor is not None:
            if hasattr(self._drive_motor, "setPower"):
                self._drive_motor.setPower(power)
            elif hasattr(self._drive_motor, "set_power"):
                self._drive_motor.set_power(power)

    def set_to_float(self) -> None:
        self.set_motor_to_float()

    def set_to_break(self) -> None:
        self.set_motor_to_break()

    def set_motor_to_float(self) -> None:
        if self._drive_motor is not None and hasattr(self._drive_motor, "setZeroPowerBehavior"):
            self._drive_motor.setZeroPowerBehavior("FLOAT")

    def set_motor_to_break(self) -> None:
        if self._drive_motor is not None and hasattr(self._drive_motor, "setZeroPowerBehavior"):
            self._drive_motor.setZeroPowerBehavior("BRAKE")

    def is_encoder_reversed(self) -> bool:
        return self.config.encoderReversed.get()

    def adjust_theta_for_encoder(self, wheel_theta: float) -> float:
        t = wheel_theta if self.config.encoderReversed.get() else (2.0 * math.pi - wheel_theta)
        t += math.pi * 0.5
        return Angle.normalize(t)

    def move(self, target_angle_rad: float, drive_power: float, ignore_angle_changes: bool) -> None:
        encoder_reversed = self.config.encoderReversed.get()

        actual_rad = Angle.normalize(self.get_angle_after_offset_rad())

        desired_rad = target_angle_rad if encoder_reversed else (2.0 * math.pi - target_angle_rad)
        desired_rad += math.pi * 0.5
        desired_rad = Angle.normalize(desired_rad)

        mag = Angle.smallest_difference(actual_rad, desired_rad)
        direction = Angle.turn_direction(actual_rad, desired_rad)
        signed_rad = -math.pi if mag == math.pi else mag * direction
        error_rad = signed_rad

        # 180 flip optimization: if error > 90 deg, flip target and reverse drive
        if abs(error_rad) > (math.pi * 0.5):
            desired_rad = Angle.normalize(desired_rad + math.pi)
            drive_power = -drive_power

            mag = Angle.smallest_difference(actual_rad, desired_rad)
            direction = Angle.turn_direction(actual_rad, desired_rad)
            signed_rad = -math.pi if mag == math.pi else mag * direction
            error_rad = signed_rad

        if abs(error_rad) < math.radians(2.0):
            turn_power = clamp(self.config.turnController.get().calculate(0.0, error_rad), -1.0, 1.0)
        else:
            turn_power = clamp(
                self.config.turnController.get().calculate(
                    Angle.turn_direction(actual_rad, desired_rad), error_rad
                ),
                -1.0,
                1.0,
            )

        servo_thresh = self.config.servoCachingThreshold.get()
        motor_thresh = self.config.motorCachingThreshold.get()

        if ignore_angle_changes:
            self._last_turn_power = 0.0
            self.set_servo_power(0.0)
        elif abs(turn_power - self._last_turn_power) > servo_thresh or (turn_power == 0.0 and self._last_turn_power != 0.0):
            self.set_servo_power(turn_power)

        if abs(drive_power - self._last_drive_power) > motor_thresh or (drive_power == 0.0 and self._last_drive_power != 0.0):
            self.set_motor_power(drive_power)

    def get_angle_after_offset_rad(self) -> float:
        return self.get_raw_angle_rad() - self.config.angleOffsetRad.get()

    def get_raw_angle_rad(self) -> float:
        if self._turn_encoder is None:
            return 0.0
        v = getattr(self._turn_encoder, "getVoltage", lambda: 0.0)()
        min_v = self.config.analogMinVoltage.get()
        max_v = self.config.analogMaxVoltage.get()
        v_range = max_v - min_v
        if abs(v_range) < 1e-6:
            return 0.0
        normalized = clamp((v - min_v) / v_range, 0.0, 1.0)
        return normalized * (2.0 * math.pi)

    def get_offset_angle_rad(self) -> float:
        rad = self.get_raw_angle_rad() - self.config.angleOffsetRad.get()
        return Angle.normalize(rad)

    def debug(self) -> Dict[str, Any]:
        raw_angle = self.get_raw_angle_rad()
        offset_angle = self.get_angle_after_offset_rad()
        return {
            "servoName": self.config.servoName.get(),
            "rawAngleRad": raw_angle,
            "rawAngleDeg": math.degrees(raw_angle),
            "angleAfterOffsetRad": offset_angle,
            "angleAfterOffsetDeg": math.degrees(offset_angle),
            "servoPower": self._last_turn_power,
            "drivePower": self._last_drive_power,
        }

    # CamelCase aliases
    setServoPower = set_servo_power
    setMotorPower = set_motor_power
    getAngleAfterOffsetRad = get_angle_after_offset_rad
    getRawAngleRad = get_raw_angle_rad
    getOffsetAngleRad = get_offset_angle_rad
