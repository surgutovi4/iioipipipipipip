from __future__ import annotations
import math
from enum import Enum


class AngleUnit(Enum):
    DEGREES = "degrees"
    RADIANS = "radians"

    def to_radians(self, heading: float) -> float:
        if self == AngleUnit.DEGREES:
            return math.radians(heading)
        return float(heading)

    def from_radians(self, radians: float) -> float:
        if self == AngleUnit.DEGREES:
            return math.degrees(radians)
        return float(radians)

    # CamelCase aliases
    toRadians = to_radians
    fromRadians = from_radians


class Angle:
    """
    Класс для работы с углами в радианах и градусах.
    Полная совместимость с com.pedropathing.utils.Angle.
    """

    TWO_PI = 2.0 * math.pi
    PI = math.pi
    Unit = AngleUnit

    @staticmethod
    def normalize(angle_rad: float) -> float:
        """Нормализует угол в диапазон [0, 2*pi)."""
        angle = angle_rad % Angle.TWO_PI
        if angle < 0.0:
            angle += Angle.TWO_PI
        return angle

    @staticmethod
    def normalize_signed(angle_rad: float) -> float:
        """Нормализует угол в диапазон [-pi, pi)."""
        angle = Angle.normalize(angle_rad)
        if angle >= Angle.PI:
            angle -= Angle.TWO_PI
        return angle

    @staticmethod
    def normalize_deg(angle_deg: float) -> float:
        """Нормализует угол в градусах в диапазон [0, 360)."""
        angle = angle_deg % 360.0
        if angle < 0.0:
            angle += 360.0
        return angle

    @staticmethod
    def normalize_signed_deg(angle_deg: float) -> float:
        """Нормализует угол в градусах в диапазон [-180, 180)."""
        angle = Angle.normalize_deg(angle_deg)
        if angle >= 180.0:
            angle -= 360.0
        return angle

    @staticmethod
    def smallest_difference(one_rad: float, two_rad: float) -> float:
        """Возвращает наименьшую абсолютную разницу между двумя углами в радианах."""
        return min(Angle.normalize(one_rad - two_rad), Angle.normalize(two_rad - one_rad))

    @staticmethod
    def error(current_rad: float, target_rad: float) -> float:
        """Возвращает ошибку угла от current к target со знаком в диапазоне [-pi, pi)."""
        return Angle.normalize_signed(target_rad - current_rad)

    @staticmethod
    def error_deg(current_deg: float, target_deg: float) -> float:
        """Возвращает ошибку угла от current к target со знаком в диапазоне [-180, 180)."""
        return Angle.normalize_signed_deg(target_deg - current_deg)

    @staticmethod
    def turn_direction(start_heading_or_error: float, end_heading_rad: float | None = None) -> float:
        """
        Определяет направление кратчайшего поворота:
        +1.0 = против часовой стрелки (CCW / влево)
        -1.0 = по часовой стрелке (CW / вправо)
        Может принимать (start_heading, end_heading) или уже нормализованную ошибку (normalized_error).
        """
        if end_heading_rad is None:
            normalized_error = Angle.normalize(start_heading_or_error)
        else:
            normalized_error = Angle.normalize(end_heading_rad - start_heading_or_error)

        if 0.0 <= normalized_error <= Angle.PI:
            return 1.0
        return -1.0

    @staticmethod
    def deg_to_rad(degrees: float) -> float:
        """Переводит градусы в радианы."""
        return math.radians(degrees)

    @staticmethod
    def rad_to_deg(radians: float) -> float:
        """Переводит радианы в градусы."""
        return math.degrees(radians)

    # CamelCase aliases
    normalizeSigned = normalize_signed
    normalizeDeg = normalize_deg
    normalizeSignedDeg = normalize_signed_deg
    smallestDifference = smallest_difference
    turnDirection = turn_direction
    degToRad = deg_to_rad
    radToDeg = rad_to_deg
