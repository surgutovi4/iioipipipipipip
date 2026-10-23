from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, Any
from ..math.vector2d import Vector2D


class SwervePod(ABC):
    """
    Интерфейс модуля Swerve-шасси (SwervePod).
    Полная эквивалентность com.pedropathing.revhub.drivetrains.SwervePod.
    """

    @abstractmethod
    def name(self) -> str:
        pass

    @abstractmethod
    def get_offset(self) -> Vector2D:
        """Смещение модуля от центра масс робота в системе координат одометрии."""
        pass

    @abstractmethod
    def get_angle(self) -> float:
        """Текущий угол поворота колеса в радианах (после применения калибровочного оффсета)."""
        pass

    @abstractmethod
    def adjust_theta_for_encoder(self, wheel_theta: float) -> float:
        """Преобразует целевой угол колеса в систему координат аналогового энкодера."""
        pass

    @abstractmethod
    def move(self, target_angle_rad: float, drive_power: float, ignore_angle_changes: bool) -> None:
        """Подает команду на установку угла колеса и мощности тягового мотора [-1.0, 1.0]."""
        pass

    @abstractmethod
    def set_to_float(self) -> None:
        """Переводит тяговый мотор в режим выбега (FLOAT)."""
        pass

    @abstractmethod
    def set_to_break(self) -> None:
        """Переводит тяговый мотор в режим активного торможения (BRAKE)."""
        pass

    @abstractmethod
    def debug(self) -> Dict[str, Any]:
        pass

    # CamelCase concrete delegating aliases
    def getOffset(self) -> Vector2D:
        return self.get_offset()

    def getAngle(self) -> float:
        return self.get_angle()

    def adjustThetaForEncoder(self, wheel_theta: float) -> float:
        return self.adjust_theta_for_encoder(wheel_theta)

    def setToFloat(self) -> None:
        return self.set_to_float()

    def setToBreak(self) -> None:
        return self.set_to_break()
