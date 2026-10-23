from __future__ import annotations
import math
from typing import Any, Optional
from ..utils.helpers import clamp


class CachedMotor:
    """
    Обертка над мотором (DcMotor / DcMotorEx) с кэшированием мощности и состояний.
    Предотвращает избыточные команды по шине I2C/USB, если изменение мощности меньше power_threshold.
    Полная эквивалентность com.pedropathing.revhub.drivetrains.CachedMotor.
    """

    def __init__(self, motor: Any, power_threshold: float = 0.005):
        self._motor = motor
        self._power_threshold = float(power_threshold)
        self._power: float = 0.0
        self._zero_power_behavior: Optional[Any] = None
        self._direction: Optional[Any] = None

    def set_power(self, power: float) -> None:
        if math.isnan(power) or math.isinf(power):
            return

        desired = clamp(float(power), -1.0, 1.0)
        exceeds_threshold = abs(self._power - desired) >= self._power_threshold
        switches_signs = math.copysign(1.0, self._power) != math.copysign(1.0, desired) if (self._power != 0 and desired != 0) else False

        if exceeds_threshold or switches_signs or (desired == 0.0 and self._power != 0.0):
            self._power = desired
            if hasattr(self._motor, "setPower"):
                self._motor.setPower(desired)
            elif hasattr(self._motor, "set_power"):
                self._motor.set_power(desired)
            elif hasattr(self._motor, "power"):
                self._motor.power = desired

    def set_zero_power_behavior(self, behavior: Any) -> None:
        if self._zero_power_behavior != behavior:
            self._zero_power_behavior = behavior
            if hasattr(self._motor, "setZeroPowerBehavior"):
                self._motor.setZeroPowerBehavior(behavior)
            elif hasattr(self._motor, "set_zero_power_behavior"):
                self._motor.set_zero_power_behavior(behavior)

    def set_direction(self, direction: Any) -> None:
        if self._direction != direction:
            self._direction = direction
            if hasattr(self._motor, "setDirection"):
                self._motor.setDirection(direction)
            elif hasattr(self._motor, "set_direction"):
                self._motor.set_direction(direction)

    def raw(self) -> Any:
        return self._motor

    @property
    def power(self) -> float:
        return self._power

    # CamelCase aliases
    setPower = set_power
    setZeroPowerBehavior = set_zero_power_behavior
    setDirection = set_direction
