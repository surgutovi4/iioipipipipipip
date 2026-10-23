from __future__ import annotations
from typing import Callable, TypeVar, Generic, Any

T = TypeVar("T")


class Validator(Generic[T]):
    """Валидатор для значений ConfigVar."""

    def __init__(self, predicate: Callable[[T], bool], name: str = "Validator"):
        self._predicate = predicate
        self._name = name

    def validate(self, value: T) -> bool:
        try:
            return bool(self._predicate(value))
        except Exception:
            return False

    def __call__(self, value: T) -> bool:
        return self.validate(value)

    @staticmethod
    def positive() -> Validator[float]:
        """Значение должно быть строго больше 0 (> 0)."""
        return Validator(lambda v: v is not None and float(v) > 0.0, "positive")

    @staticmethod
    def nonnegative() -> Validator[float]:
        """Значение должно быть неотрицательным (>= 0)."""
        return Validator(lambda v: v is not None and float(v) >= 0.0, "nonnegative")

    @staticmethod
    def negative() -> Validator[float]:
        """Значение должно быть строго меньше 0 (< 0)."""
        return Validator(lambda v: v is not None and float(v) < 0.0, "negative")

    @staticmethod
    def nonpositive() -> Validator[float]:
        """Значение должно быть неположительным (<= 0)."""
        return Validator(lambda v: v is not None and float(v) <= 0.0, "nonpositive")

    @staticmethod
    def nonnull() -> Validator[Any]:
        """Значение не должно быть None."""
        return Validator(lambda v: v is not None, "nonnull")

    @staticmethod
    def in_range(lower: float, upper: float) -> Validator[float]:
        """Значение должно находиться в диапазоне [lower, upper]."""
        return Validator(lambda v: v is not None and lower <= float(v) <= upper, f"in_range[{lower}, {upper}]")
