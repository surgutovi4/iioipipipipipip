from __future__ import annotations
import math
from abc import ABC, abstractmethod
from typing import Dict, Any
from .drive_powers import DrivePowers


class Drivetrain(ABC):
    """
    Абстрактный базовый класс шасси робота.
    Полная эквивалентность com.pedropathing.drivetrain.Drivetrain.
    """

    @abstractmethod
    def drive(self, powers: DrivePowers, manual: bool = False) -> None:
        """Подает мощности на шасси."""
        pass

    @abstractmethod
    def max_scaling(self, current: DrivePowers, delta: DrivePowers) -> float:
        """
        Возвращает максимальный коэффициент lambda в диапазоне [0, 1],
        такой что current + lambda * delta не приводит к насыщению мощности колес (> 1.0).
        """
        pass

    def stop(self, brake: bool = False) -> None:
        """Останавливает все моторы шасси."""
        pass

    def debug(self) -> Dict[str, Any]:
        return {}

    def interpolate_acceleration(self, x_radius: float, y_radius: float, theta: float) -> float:
        """
        Астроидная огибающая ускорения (astroid acceleration envelope).
        1.0 / (|cos^3(theta)| / xRadius + |sin^3(theta)| / yRadius)
        """
        cos_val = abs(math.cos(theta))
        cos3 = cos_val * cos_val * cos_val
        sin_val = abs(math.sin(theta))
        sin3 = sin_val * sin_val * sin_val
        denom = cos3 / x_radius + sin3 / y_radius
        if denom < 1e-12:
            return 1e9
        return 1.0 / denom

    @abstractmethod
    def interpolate_velocity(self, x_radius: float, y_radius: float, theta: float) -> float:
        """Интерполяция профиля скорости в зависимости от направления theta."""
        pass

    # CamelCase aliases
    def maxScaling(self, current: DrivePowers, delta: DrivePowers) -> float:
        return self.max_scaling(current, delta)

    def interpolateAcceleration(self, x_radius: float, y_radius: float, theta: float) -> float:
        return self.interpolate_acceleration(x_radius, y_radius, theta)

    def interpolateVelocity(self, x_radius: float, y_radius: float, theta: float) -> float:
        return self.interpolate_velocity(x_radius, y_radius, theta)
