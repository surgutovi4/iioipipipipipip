from __future__ import annotations
import math
from typing import List, Sequence, TYPE_CHECKING

if TYPE_CHECKING:
    from ..math.vector2d import Vector2D


class Control:
    """Утилиты управления и распределения мощностей (Control.java)."""

    @staticmethod
    def get_remaining_magnitude(total_magnitude: float, used_magnitude: float) -> float:
        """
        Вычисляет остаточную величину на единичном круге/сфере после вычитания использованной компоненты.
        """
        diff = total_magnitude * total_magnitude - used_magnitude * used_magnitude
        return math.sqrt(max(0.0, diff))

    @staticmethod
    def allocate_power(requested: float, budget: float) -> float:
        """
        Выделяет мощность для компоненты управления в пределах доступного бюджета.
        """
        return math.copysign(min(abs(requested), budget), requested)

    @staticmethod
    def find_normalizing_scaling(
        static_vector: 'Vector2D', variable_vector: 'Vector2D', max_power_scaling: float
    ) -> float:
        """
        Находит масштабный коэффициент для variable_vector, чтобы сумма static_vector + scaling * variable_vector
        не превышала max_power_scaling.
        """
        a = variable_vector.x * variable_vector.x + variable_vector.y * variable_vector.y
        if a < 1e-12:
            return 1.0
        b = static_vector.x * variable_vector.x + static_vector.y * variable_vector.y
        c = static_vector.x * static_vector.x + static_vector.y * static_vector.y - max_power_scaling * max_power_scaling
        discrim = b * b - a * c
        if discrim < 0:
            return 0.0
        scaling = (-b + math.sqrt(discrim)) / a
        return max(0.0, min(1.0, scaling))

    @staticmethod
    def cosine_scale(error: float, falloff_radius: float) -> float:
        """
        Косинусное масштабирование выходной мощности: уменьшает тягу при сильном отклонении от траектории.
        """
        if falloff_radius <= 1e-9:
            return 1.0
        clamped = min(abs(error) * ((math.pi * 0.5) / falloff_radius), math.pi * 0.5)
        return math.cos(clamped)

    @staticmethod
    def clamp_braking_power(power: float, direction_of_motion: float, max_braking_power: float) -> float:
        """
        Ограничивает тормозную мощность, направленную против движения робота,
        для предотвращения бросков тока, перегрева моторов и просадки напряжения батареи.
        """
        if direction_of_motion * power >= 0.0:
            return power
        return math.copysign(min(abs(power), max_braking_power), power)

    @staticmethod
    def desaturate(powers: Sequence[float]) -> List[float]:
        """
        Пропорционально масштабирует список мощностей, если любая из них превышает 1.0.
        """
        max_p = 1.0
        for p in powers:
            if abs(p) > max_p:
                max_p = abs(p)

        if max_p > 1.0:
            return [p / max_p for p in powers]
        return list(powers)

    # CamelCase aliases for 100% Java compatibility
    getRemainingMagnitude = get_remaining_magnitude
    allocatePower = allocate_power
    findNormalizingScaling = find_normalizing_scaling
    cosineScale = cosine_scale
    clampBrakingPower = clamp_braking_power
