from __future__ import annotations
import math
from typing import Callable, Union, TYPE_CHECKING
from ..math.pose import Pose
from ..math.vector2d import Vector2D
from ..utils.angle import Angle

if TYPE_CHECKING:
    from ..curves.curve import Curve
    from .piecewise_interpolator import PiecewiseInterpolator


class Interpolator:
    """
    Интерполятор ориентации робота (heading) вдоль кривой.
    Все значения углов выдаются и принимаются в ГРАДУСАХ [0, 360).
    Полная эквивалентность com.pedropathing.paths.interpolator.Interpolator.
    """

    def __init__(self, func: Callable[['Curve', float], float]):
        self._func = func

    def interpolate(self, curve: 'Curve', t: float) -> float:
        """Возвращает целевую ориентацию в градусах [0, 360)."""
        return Angle.normalize_deg(self._func(curve, t))

    def reverse(self) -> Interpolator:
        """Инвертирует ориентацию на 180 градусов (движение задом)."""
        outer = self
        return Interpolator(lambda c, t: Angle.normalize_deg(outer.interpolate(c, t) + 180.0))

    @staticmethod
    def tangent() -> Interpolator:
        """Робот всегда смотрит по направлению касательной кривой (в градусах)."""
        return Interpolator(lambda c, t: math.degrees(c.tangent(t).theta()))

    @staticmethod
    def reverse_tangent() -> Interpolator:
        """Робот всегда смотрит против касательной кривой (задом)."""
        return Interpolator.tangent().reverse()

    @staticmethod
    def constant(heading: Union[float, Pose]) -> Interpolator:
        """Постоянная ориентация робота на протяжении всего пути (в градусах)."""
        h_deg = heading.heading() if isinstance(heading, Pose) else float(heading)
        final_heading = Angle.normalize_deg(h_deg)
        return Interpolator(lambda c, t: final_heading)

    @staticmethod
    def constant_deg(heading_deg: float) -> Interpolator:
        return Interpolator.constant(heading_deg)

    @staticmethod
    def linear(start: Union[float, Pose], end: Union[float, Pose]) -> Interpolator:
        """Плавный поворот по кратчайшей дуге окружности (в градусах)."""
        s = start.heading() if isinstance(start, Pose) else float(start)
        e = end.heading() if isinstance(end, Pose) else float(end)
        final_start = Angle.normalize_deg(s)
        final_end = Angle.normalize_deg(e)
        delta_heading = Angle.error_deg(final_start, final_end)
        return Interpolator(lambda c, t: Angle.normalize_deg(final_start + delta_heading * c.path_completion(t)))

    @staticmethod
    def linear_deg(start_deg: float, end_deg: float) -> Interpolator:
        return Interpolator.linear(start_deg, end_deg)

    @staticmethod
    def long_linear(start: Union[float, Pose], end: Union[float, Pose]) -> Interpolator:
        """Плавный поворот по большей дуге окружности (в градусах)."""
        s = start.heading() if isinstance(start, Pose) else float(start)
        e = end.heading() if isinstance(end, Pose) else float(end)
        final_start = Angle.normalize_deg(s)
        final_end = Angle.normalize_deg(e)
        diff = abs(Angle.error_deg(final_start, final_end))
        dir_sign = 1.0 if Angle.error_deg(final_start, final_end) >= 0 else -1.0
        delta_heading = -dir_sign * (360.0 - diff)
        return Interpolator(lambda c, t: Angle.normalize_deg(final_start + delta_heading * c.path_completion(t)))

    @staticmethod
    def longLinear(start: Union[float, Pose], end: Union[float, Pose]) -> Interpolator:
        return Interpolator.long_linear(start, end)

    @staticmethod
    def facing_point(point: Union[Vector2D, Pose]) -> Interpolator:
        """Робот непрерывно направлен носом на указанную точку поля (в градусах)."""
        target = point.to_vector2d() if isinstance(point, Pose) else point
        return Interpolator(lambda c, t: math.degrees(target.minus(c.get(t)).theta()))

    @staticmethod
    def facingPoint(point: Union[Vector2D, Pose]) -> Interpolator:
        return Interpolator.facing_point(point)

    @staticmethod
    def piecewise() -> 'PiecewiseInterpolator':
        from .piecewise_interpolator import PiecewiseInterpolator
        return PiecewiseInterpolator()

    # Predefined tangent singleton
    tangent_interpolator: Interpolator = None


Interpolator.tangent_interpolator = Interpolator.tangent()
