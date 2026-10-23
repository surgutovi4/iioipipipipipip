from __future__ import annotations
import math
import time
from abc import ABC, abstractmethod
from typing import Callable, List, Optional, Union
from ..utils.helpers import signum


class Controller(ABC):
    """
    Базовый абстрактный класс регулятора (обратной связи или фидфорварда).
    Полная совместимость с com.pedropathing.controllers.Controller.
    """

    @abstractmethod
    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        """Вычисляет управляющее воздействие по целевому значению, ошибке и опциональной производной."""
        pass

    def reset(self) -> None:
        """Сбрасывает внутреннее состояние (интегралы, память ошибок)."""
        pass

    def plus(self, other: Controller) -> Controller:
        return Controller.sum(self, other)

    def minus(self, other: Controller) -> Controller:
        from .controller import _DifferenceController
        return _DifferenceController(self, other)

    def times(self, scalar: float) -> Controller:
        from .controller import _ScaledController
        return _ScaledController(self, scalar)

    def __add__(self, other: Controller) -> Controller:
        return self.plus(other)

    def __sub__(self, other: Controller) -> Controller:
        return self.minus(other)

    def __mul__(self, scalar: Union[int, float]) -> Controller:
        return self.times(float(scalar))

    # Static factories
    @staticmethod
    def zero() -> Controller:
        return _ZeroController()

    @staticmethod
    def pid(kp: float, ki: float, kd: float) -> PIDController:
        from .pid import PIDController
        return PIDController(kp, ki, kd)

    @staticmethod
    def piecewise(baseline: Controller) -> PiecewiseController:
        from .piecewise import PiecewiseController
        return PiecewiseController(baseline)

    @staticmethod
    def sum(*controllers: Controller) -> Controller:
        return _SumController(list(controllers))

    @staticmethod
    def static_feedforward(ks: Union[float, Callable[[], float]]) -> Controller:
        return _StaticFeedforward(ks)

    @staticmethod
    def static_target_feedforward(ks: Union[float, Callable[[], float]]) -> Controller:
        return _StaticTargetFeedforward(ks)

    @staticmethod
    def proportional_feedforward(kv: Union[float, Callable[[], float]]) -> Controller:
        return _ProportionalFeedforward(kv)

    @staticmethod
    def proportional(kp: Union[float, Callable[[], float]]) -> Controller:
        return _Proportional(kp)

    @staticmethod
    def integral(
        ki: Union[float, Callable[[], float]],
        izone: Optional[Union[float, Callable[[], float]]] = None,
        decay: Optional[Union[float, Callable[[], float]]] = None,
        max_i: Optional[Union[float, Callable[[], float]]] = None,
    ) -> Controller:
        return _Integral(ki, izone, decay, max_i)

    @staticmethod
    def derivative(kd: Union[float, Callable[[], float]]) -> Controller:
        return _Derivative(kd)

    # CamelCase aliases
    staticFeedforward = static_feedforward
    staticTargetFeedforward = static_target_feedforward
    proportionalFeedforward = proportional_feedforward


class _ZeroController(Controller):
    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        return 0.0


class _SumController(Controller):
    def __init__(self, controllers: List[Controller]):
        self._controllers = controllers

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        return sum(c.calculate(target, error, derivative) for c in self._controllers)

    def reset(self) -> None:
        for c in self._controllers:
            c.reset()


class _DifferenceController(Controller):
    def __init__(self, first: Controller, second: Controller):
        self._first = first
        self._second = second

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        return self._first.calculate(target, error, derivative) - self._second.calculate(target, error, derivative)

    def reset(self) -> None:
        self._first.reset()
        self._second.reset()


class _ScaledController(Controller):
    def __init__(self, controller: Controller, scalar: float):
        self._controller = controller
        self._scalar = float(scalar)

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        return self._controller.calculate(target, error, derivative) * self._scalar

    def reset(self) -> None:
        self._controller.reset()


class _StaticFeedforward(Controller):
    def __init__(self, ks: Union[float, Callable[[], float]]):
        self._ks = ks if callable(ks) else (lambda: float(ks))

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        return self._ks() * signum(error)


class _StaticTargetFeedforward(Controller):
    def __init__(self, ks: Union[float, Callable[[], float]]):
        self._ks = ks if callable(ks) else (lambda: float(ks))

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        return self._ks() * signum(target)


class _ProportionalFeedforward(Controller):
    def __init__(self, kv: Union[float, Callable[[], float]]):
        self._kv = kv if callable(kv) else (lambda: float(kv))

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        return self._kv() * target


class _Proportional(Controller):
    def __init__(self, kp: Union[float, Callable[[], float]]):
        self._kp = kp if callable(kp) else (lambda: float(kp))

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        return self._kp() * error


class _Integral(Controller):
    def __init__(
        self,
        ki: Union[float, Callable[[], float]],
        izone: Optional[Union[float, Callable[[], float]]] = None,
        decay: Optional[Union[float, Callable[[], float]]] = None,
        max_i: Optional[Union[float, Callable[[], float]]] = None,
    ):
        self._ki = ki if callable(ki) else (lambda: float(ki))
        self._izone = (izone if callable(izone) else (lambda: float(izone))) if izone is not None else None
        self._decay = (decay if callable(decay) else (lambda: float(decay))) if decay is not None else None
        self._max_i = (max_i if callable(max_i) else (lambda: float(max_i))) if max_i is not None else None
        self._integral = 0.0
        self._prev_time = 0.0

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        now = time.perf_counter()
        if self._prev_time <= 0.0:
            self._prev_time = now
            return 0.0
        dt = now - self._prev_time
        self._prev_time = now

        if self._izone is not None:
            if abs(error) < self._izone():
                if self._decay is not None:
                    self._integral *= self._decay()
                self._integral += error * dt
                if self._max_i is not None:
                    cap = self._max_i()
                    self._integral = max(-cap, min(cap, self._integral))
        else:
            self._integral += error * dt

        return self._ki() * self._integral

    def reset(self) -> None:
        self._integral = 0.0
        self._prev_time = 0.0


class _Derivative(Controller):
    def __init__(self, kd: Union[float, Callable[[], float]]):
        self._kd = kd if callable(kd) else (lambda: float(kd))
        self._prev_error = 0.0
        self._prev_time = 0.0
        self._first = True

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        if derivative is not None:
            return -self._kd() * derivative

        now = time.perf_counter()
        if self._first or self._prev_time <= 0.0:
            self._prev_time = now
            self._prev_error = error
            self._first = False
            return 0.0
        dt = now - self._prev_time
        self._prev_time = now

        if dt < 1e-3:
            return 0.0

        deriv = (error - self._prev_error) / dt
        self._prev_error = error
        return self._kd() * deriv

    def reset(self) -> None:
        self._prev_error = 0.0
        self._prev_time = 0.0
        self._first = True
