from __future__ import annotations
import math
from typing import List, Optional, Tuple, Any, Dict, Union
from .drivetrain import Drivetrain
from .drive_powers import DrivePowers
from .cached_motor import CachedMotor
from ..config.config_var import ConfigVar
from ..config.validator import Validator
from ..utils.helpers import clamp


class MecanumConfig:
    """
    Конфигурация меканум-шасси (com.pedropathing.revhub.drivetrains.MecanumConfig).
    """

    def __init__(self):
        self.frontLeftName: ConfigVar[str] = ConfigVar.of("frontLeft")
        self.frontRightName: ConfigVar[str] = ConfigVar.of("frontRight")
        self.backLeftName: ConfigVar[str] = ConfigVar.of("backLeft")
        self.backRightName: ConfigVar[str] = ConfigVar.of("backRight")

        self.powerThreshold: ConfigVar[float] = ConfigVar.of(0.005, Validator.nonnegative())
        self.manualBrakeMode: ConfigVar[bool] = ConfigVar.of(False)

        # Aliases
        self.front_left_name = self.frontLeftName
        self.front_right_name = self.frontRightName
        self.back_left_name = self.backLeftName
        self.back_right_name = self.backRightName
        self.power_threshold = self.powerThreshold
        self.manual_brake_mode = self.manualBrakeMode


class Mecanum(Drivetrain):
    """
    Меканум-шасси для PedroLib.
    Полная эквивалентность com.pedropathing.revhub.drivetrains.Mecanum.
    Поддерживает как REV Hub моторы (DcMotor / CachedMotor), так и высокоуровневый chassis из Eternity SDK.
    """

    FL = 0
    FR = 1
    BL = 2
    BR = 3

    def __init__(
        self,
        hardware_or_chassis: Any = None,
        config: Optional[MecanumConfig] = None,
        front_left: Any = None,
        front_right: Any = None,
        back_left: Any = None,
        back_right: Any = None,
        mecanum_chassis: Any = None,
        **kwargs: Any,
    ):
        if mecanum_chassis is not None and hardware_or_chassis is None:
            hardware_or_chassis = mecanum_chassis
        self.config = config if config is not None else MecanumConfig()
        self._chassis: Any = None
        self._motors: List[CachedMotor] = []
        self._wheel_powers: List[float] = [0.0, 0.0, 0.0, 0.0]
        self._power_scale: float = 1.0
        self._drive_powers: DrivePowers = DrivePowers.zero()

        deadband = self.config.powerThreshold.get()

        if front_left is not None and front_right is not None and back_left is not None and back_right is not None:
            self._motors = [
                CachedMotor(front_left, deadband),
                CachedMotor(front_right, deadband),
                CachedMotor(back_left, deadband),
                CachedMotor(back_right, deadband),
            ]
        elif hardware_or_chassis is not None:
            # Check if it has get() like HardwareMap
            if hasattr(hardware_or_chassis, "get") and callable(hardware_or_chassis.get):
                try:
                    fl_m = hardware_or_chassis.get(self.config.frontLeftName.get())
                    fr_m = hardware_or_chassis.get(self.config.frontRightName.get())
                    bl_m = hardware_or_chassis.get(self.config.backLeftName.get())
                    br_m = hardware_or_chassis.get(self.config.backRightName.get())
                    self._motors = [
                        CachedMotor(fl_m, deadband),
                        CachedMotor(fr_m, deadband),
                        CachedMotor(bl_m, deadband),
                        CachedMotor(br_m, deadband),
                    ]
                except Exception:
                    self._chassis = hardware_or_chassis
            else:
                self._chassis = hardware_or_chassis

    @property
    def chassis(self) -> Any:
        return self._chassis

    def set_chassis(self, chassis: Any) -> None:
        self._chassis = chassis

    @staticmethod
    def compute_wheel_powers_unnormalized(powers: DrivePowers) -> List[float]:
        """
        FL = forward - strafe - turn
        FR = forward + strafe + turn
        BL = forward + strafe - turn
        BR = forward - strafe + turn
        """
        fwd = powers.forward
        strafe = powers.strafe
        turn = powers.turn

        fl = fwd - strafe - turn
        fr = fwd + strafe + turn
        bl = fwd + strafe - turn
        br = fwd - strafe + turn
        return [fl, fr, bl, br]

    computeWheelPowersUnnormalized = compute_wheel_powers_unnormalized

    def apply_drive(self, powers: DrivePowers) -> None:
        self._drive_powers = powers
        raw_powers = self.compute_wheel_powers_unnormalized(powers)

        max_power = 1.0
        for p in raw_powers:
            if abs(p) > max_power:
                max_power = abs(p)

        self._power_scale = 1.0 / max_power

        for i in range(4):
            scaled_p = raw_powers[i] / max_power
            self._wheel_powers[i] = scaled_p
            if self._motors and i < len(self._motors):
                self._motors[i].set_power(scaled_p)

        if self._chassis is not None:
            if hasattr(self._chassis, "drive"):
                self._chassis.drive(
                    x=powers.strafe,
                    y=powers.forward,
                    turn=powers.turn,
                    speed_scale=1.0,
                )
            elif hasattr(self._chassis, "send"):
                self._chassis.send(motors=self._wheel_powers)

    applyDrive = apply_drive

    def drive(self, powers: DrivePowers, manual: bool = False) -> None:
        brake_mode = manual and self.config.manualBrakeMode.get()
        self.set_zero_power_behavior("BRAKE" if brake_mode else "FLOAT")
        self.apply_drive(powers)

    def stop(self, brake: Optional[bool] = None) -> None:
        do_brake = self.config.manualBrakeMode.get() if brake is None else brake
        self.set_zero_power_behavior("BRAKE" if do_brake else "FLOAT")

        self._wheel_powers = [0.0, 0.0, 0.0, 0.0]
        for m in self._motors:
            m.set_power(0.0)

        if self._chassis is not None and hasattr(self._chassis, "stop"):
            self._chassis.stop()

    def set_zero_power_behavior(self, behavior: Any) -> None:
        for m in self._motors:
            m.set_zero_power_behavior(behavior)

    setZeroPowerBehavior = set_zero_power_behavior

    def max_scaling(self, current: DrivePowers, delta: DrivePowers) -> float:
        """
        Точное решение LP (Linear Programming) для масштабирования вектора без насыщения моторов:
        lambda = min_{i} { (1 - a_i)/b_i , (-1 - a_i)/b_i } для всех положительных t.
        """
        lambda_val = 1.0
        current_powers = self.compute_wheel_powers_unnormalized(current)
        delta_powers = self.compute_wheel_powers_unnormalized(delta)

        for i in range(4):
            a = current_powers[i]
            b = delta_powers[i]

            if abs(b) < 1e-9:
                continue

            t1 = (1.0 - a) / b
            t2 = (-1.0 - a) / b

            if 0.0 <= t1 < lambda_val:
                lambda_val = t1
            if 0.0 <= t2 < lambda_val:
                lambda_val = t2

        return clamp(lambda_val, 0.0, 1.0)

    maxScaling = max_scaling

    def interpolate_velocity(self, x_radius: float, y_radius: float, theta: float) -> float:
        """
        Ромбовидный профиль скорости меканум-колес (diamond profile).
        1.0 / (|cos(theta)| / xRadius + |sin(theta)| / yRadius)
        """
        denom = abs(math.cos(theta)) / x_radius + abs(math.sin(theta)) / y_radius
        if denom < 1e-12:
            return 1e9
        return 1.0 / denom

    interpolateVelocity = interpolate_velocity

    def debug(self) -> Dict[str, Any]:
        return {
            "forward": self._drive_powers.forward,
            "strafe": self._drive_powers.strafe,
            "turn": self._drive_powers.turn,
            "powerScale": self._power_scale,
            "leftFrontWheelPower": self._wheel_powers[self.FL],
            "rightFrontWheelPower": self._wheel_powers[self.FR],
            "leftBackWheelPower": self._wheel_powers[self.BL],
            "rightBackWheelPower": self._wheel_powers[self.BR],
        }


# Backward compatibility alias
MecanumDrivetrain = Mecanum
