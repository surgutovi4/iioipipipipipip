from __future__ import annotations
from typing import Any


class Encoder:
    """
    Класс для считывания приращения положения одометрического колеса (Encoder.java).
    """

    FORWARD: float = 1.0
    REVERSE: float = -1.0

    def __init__(self, motor: Any):
        self._motor = motor
        self._previous_position: float = 0.0
        self._current_position: float = 0.0
        self._multiplier: float = self.FORWARD
        self.reset()

    def set_direction(self, multiplier: float) -> None:
        self._multiplier = float(multiplier)

    setDirection = set_direction

    def reset(self) -> None:
        pos = self._get_raw_position()
        self._previous_position = pos
        self._current_position = pos

    def update(self) -> None:
        self._previous_position = self._current_position
        self._current_position = self._get_raw_position()

    def get_multiplier(self) -> float:
        return self._multiplier

    getMultiplier = get_multiplier

    def get_delta_position(self) -> float:
        return self.get_multiplier() * (self._current_position - self._previous_position)

    getDeltaPosition = get_delta_position

    def _get_raw_position(self) -> float:
        if hasattr(self._motor, "getCurrentPosition"):
            return float(self._motor.getCurrentPosition())
        elif hasattr(self._motor, "get_current_position"):
            return float(self._motor.get_current_position())
        elif hasattr(self._motor, "position"):
            return float(self._motor.position)
        return 0.0
