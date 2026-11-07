"""
Eternity Control Hub 2.0 — Библиотека движения относительно оператора (Field-Centric / Operator-Relative Drive).
================================================================================================================
Реализует кинематическое преобразование вектора направления стика оператора в вектор движения робота
по формуле поворота системы координат (programs/formula.png):

    x2 = x1 * cos(-θ) - y1 * sin(-θ)
    y2 = x1 * sin(-θ) + y1 * cos(-θ)

Где:
    (x1, y1) — вектор отклонения стика оператора (x1 = strafe/вправо, y1 = forward/вперед)
    (x2, y2) — итоговый вектор движения шасси робота (в собственной системе координат робота)
    θ        — угол ориентации робота относительно оператора (в градусах, против часовой стрелки / REV Hub)
"""

from __future__ import annotations

import math
from typing import Optional, Union, Callable, Tuple, Any


def calculate_operator_vector(x1: float, y1: float, theta_deg: float) -> Tuple[float, float]:
    """
    Преобразование вектора стика оператора в вектор движения шасси робота по формуле из formula.png:
        x2 = x1 * cos(-θ) - y1 * sin(-θ)
        y2 = x1 * sin(-θ) + y1 * cos(-θ)

    :param x1: Вектор стика по X (+ вправо, - влево)
    :param y1: Вектор стика по Y (+ вперед, - назад)
    :param theta_deg: Текущий угол поворота робота в градусах (+ влево / CCW, - вправо / CW)
    :return: Кортеж (x2, y2) — итоговый вектор скоростей для шасси робота
    """
    theta_rad = math.radians(theta_deg)
    cos_t = math.cos(-theta_rad)
    sin_t = math.sin(-theta_rad)

    x2 = x1 * cos_t - y1 * sin_t
    y2 = x1 * sin_t + y1 * cos_t

    return x2, y2


def calculate_operator_vector_rad(x1: float, y1: float, theta_rad: float) -> Tuple[float, float]:
    """
    Преобразование вектора стика в радианах:
        x2 = x1 * cos(-θ) - y1 * sin(-θ)
        y2 = x1 * sin(-θ) + y1 * cos(-θ)
    """
    cos_t = math.cos(-theta_rad)
    sin_t = math.sin(-theta_rad)

    x2 = x1 * cos_t - y1 * sin_t
    y2 = x1 * sin_t + y1 * cos_t

    return x2, y2


# Псевдонимы функций для удобства
field_centric_transform = calculate_operator_vector
operator_relative_transform = calculate_operator_vector


class OperatorDrive:
    """
    Класс управления движением относительно оператора (Field-Centric Drive).

    Связывает меканум-шасси и источник угла ориентации (гироскоп Pinpoint / IMU),
    автоматически пересчитывая векторы стиков оператора в систему координат робота.
    """

    def __init__(
        self,
        mecanum: Optional[Any] = None,
        heading_source: Optional[Union[object, Callable[[], float]]] = None,
        invert_gyro: bool = False,
        initial_offset_deg: float = 0.0,
    ):
        """
        :param mecanum: Экземпляр MecanumDrive (опционально, если None — можно только вычислять векторы)
        :param heading_source: Объект датчика (Pinpoint) или функция, возвращающая текущий угол в градусах
        :param invert_gyro: Инвертировать знак показаний гироскопа
        :param initial_offset_deg: Начальное смещение угла (по умолчанию 0.0°)
        """
        self.mecanum = mecanum
        self.heading_source = heading_source
        self.invert_gyro = bool(invert_gyro)
        self.heading_offset = float(initial_offset_deg)

    def _read_raw_heading(self) -> float:
        """Считывает сырой угол с источника ориентации."""
        if self.heading_source is None:
            return 0.0

        try:
            if callable(self.heading_source):
                return float(self.heading_source())
            elif hasattr(self.heading_source, "get_heading"):
                return float(self.heading_source.get_heading())
            elif hasattr(self.heading_source, "get_yaw"):
                return float(self.heading_source.get_yaw())
            elif hasattr(self.heading_source, "heading"):
                return float(self.heading_source.heading)
            elif hasattr(self.heading_source, "yaw"):
                return float(self.heading_source.yaw)
        except Exception as e:
            print(f"[OperatorDrive] Ошибка чтения угла с источника: {e}")

        return 0.0

    def get_heading(self) -> float:
        """
        Возвращает текущий угол ориентации робота относительно оператора
        в градусах в диапазоне [-180.0, +180.0]°.
        0° = робот смотрит вперед (от оператора).
        +90° = робот повернут влево (CCW).
        -90° = робот повернут вправо (CW).
        """
        raw = self._read_raw_heading()
        if self.invert_gyro:
            raw = -raw

        val = raw - self.heading_offset
        # Нормализация в диапазон [-180.0, +180.0]°
        normalized = (val + 180.0) % 360.0 - 180.0
        return normalized

    def get_current_heading(self) -> float:
        """Псевдоним get_heading() для обратной совместимости."""
        return self.get_heading()

    def reset_heading(self, new_angle_deg: float = 0.0) -> None:
        """
        Сбрасывает текущее направление робота в заданный угол (по умолчанию 0° — вперед).
        Калибрует нулевую точку относительно текущей позы робота.
        """
        raw = self._read_raw_heading()
        if self.invert_gyro:
            raw = -raw

        self.heading_offset = raw - new_angle_deg
        print(f"[OperatorDrive] Угол сброшен: теперь текущее направление = {new_angle_deg:.1f}° (offset={self.heading_offset:.2f}°)")

    def calculate(self, x_oper: float, y_oper: float, heading_deg: Optional[float] = None) -> Tuple[float, float]:
        """
        Вычисляет итоговый вектор движения робота (x2, y2) из вектора оператора (x1, y1).
        Использует формулу:
            x2 = x1 * cos(-θ) - y1 * sin(-θ)
            y2 = x1 * sin(-θ) + y1 * cos(-θ)

        :param x_oper: Стиковый X оператора (x1)
        :param y_oper: Стиковый Y оператора (y1)
        :param heading_deg: Опциональный угол робота (если None, считывается автоматически)
        :return: Кортеж (x2, y2)
        """
        theta = self.get_heading() if heading_deg is None else float(heading_deg)
        return calculate_operator_vector(x1=x_oper, y1=y_oper, theta_deg=theta)

    def drive(
        self,
        x_field: float,
        y_field: float,
        turn: float = 0.0,
        speed_scale: float = 1.0,
        heading_deg: Optional[float] = None,
    ) -> Tuple[float, float]:
        """
        Преобразует вектор оператора по формуле и подает тягу на меканум-шасси.

        :param x_field: Сигнал стика по X (+ вправо, - влево относительно оператора)
        :param y_field: Сигнал стика по Y (+ вперед, - назад относительно оператора)
        :param turn: Вращение (+ по часовой / вправо, - против часовой / влево)
        :param speed_scale: Коэффициент ограничения скорости (0.0 .. 1.0)
        :param heading_deg: Принудительный угол ориентации (если None, берется с гироскопа)
        :return: (x2, y2) — результирующий вектор, поданный на шасси
        """
        x_robot, y_robot = self.calculate(x_oper=x_field, y_oper=y_field, heading_deg=heading_deg)

        if self.mecanum is not None and hasattr(self.mecanum, "drive"):
            self.mecanum.drive(x=x_robot, y=y_robot, turn=turn, speed_scale=speed_scale)

        return x_robot, y_robot

    def stop(self) -> None:
        """Останавливает шасси."""
        if self.mecanum is not None and hasattr(self.mecanum, "stop"):
            self.mecanum.stop()


# Полная совместимость со старыми названиями
FieldCentricDrive = OperatorDrive
