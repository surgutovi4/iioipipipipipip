from __future__ import annotations
import time
from typing import Optional
from .controller import Controller


class PIDController(Controller):
    """
    Классический PID-регулятор с учетом времени dt (в секундах),
    поддержкой дифференцирования по ошибке или напрямую по скорости (velocity),
    и защитой от деления на нулевой dt (полный аналог PIDController.java).
    """

    def __init__(self, kp: float = 0.0, ki: float = 0.0, kd: float = 0.0, max_integral: float = 1.0):
        self.kP = float(kp)
        self.kI = float(ki)
        self.kD = float(kd)
        self.max_integral = float(max_integral)

        self._integral = 0.0
        self._previous_error = 0.0
        self._previous_time = 0.0
        self._first_update = True

    @property
    def kp(self) -> float:
        return self.kP

    @kp.setter
    def kp(self, val: float) -> None:
        self.kP = float(val)

    @property
    def ki(self) -> float:
        return self.kI

    @ki.setter
    def ki(self, val: float) -> None:
        self.kI = float(val)

    @property
    def kd(self) -> float:
        return self.kD

    @kd.setter
    def kd(self, val: float) -> None:
        self.kD = float(val)

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        now = time.perf_counter()

        if self._first_update or self._previous_time <= 0.0:
            dt = 0.0
            self._previous_time = now
            self._previous_error = error
            self._first_update = False
        else:
            dt = now - self._previous_time
            self._previous_time = now

        # Если dt слишком мал (< 1 мс), возвращаем пропорционально-интегральную часть
        if dt <= 1e-3:
            return error * self.kP + self._integral * self.kI

        # Накопление интеграла с ограничением (anti-windup)
        self._integral += error * dt
        if self.max_integral > 0.0:
            self._integral = max(-self.max_integral, min(self.max_integral, self._integral))

        # Вычисление производной
        if derivative is not None:
            # Если передана скорость напрямую, вычитаем ее: error*kP + integral*kI - vel*kD
            d_term = -derivative * self.kD
        else:
            error_deriv = (error - self._previous_error) / dt
            d_term = error_deriv * self.kD

        self._previous_error = error

        return error * self.kP + self._integral * self.kI + d_term

    def reset(self) -> None:
        self._integral = 0.0
        self._previous_error = 0.0
        self._previous_time = 0.0
        self._first_update = True

    def __repr__(self) -> str:
        return f"PIDController(kP={self.kP}, kI={self.kI}, kD={self.kD})"
