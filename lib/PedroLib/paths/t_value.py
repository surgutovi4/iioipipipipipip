from __future__ import annotations


class TValue:
    """Проверка допустимости параметра t [0, 1] с числовым допуском (com.pedropathing.paths.TValue)."""

    EPSILON = 1e-6

    @classmethod
    def check(cls, t: float) -> None:
        if t < -cls.EPSILON or t > 1.0 + cls.EPSILON:
            raise ValueError(f"t должно быть в диапазоне [0, 1], но получено {t:.6f}")
