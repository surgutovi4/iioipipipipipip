from __future__ import annotations
from typing import Union
from .curve import Curve
from ..math.vector2d import Vector2D, FloatCallable
from ..math.pose import Pose
from ..paths.t_value import TValue
from ..utils.helpers import clamp


class Line(Curve):
    """
    Прямой отрезок от точки start до точки end.
    Является частным случаем параметрической кривой с нулевой кривизной.
    Полная эквивалентность com.pedropathing.paths.curves.Line.
    """

    def __init__(self, start: Union[Vector2D, Pose], end: Union[Vector2D, Pose]):
        if isinstance(start, Pose):
            self._start = start.to_vector2d()
        else:
            self._start = start

        if isinstance(end, Pose):
            self._end = end.to_vector2d()
        else:
            self._end = end

        self._length = self._start.distance(self._end)
        self._displacement = self._end.minus(self._start)

        if self._displacement.magnitude() == 0.0:
            raise ValueError("Line cannot have zero length")

        self._tangent = self._displacement.normalized()

    def start_point(self) -> Vector2D:
        return self._start

    def end_point(self) -> Vector2D:
        return self._end

    def get(self, t: float) -> Vector2D:
        TValue.check(t)
        return self._start.plus(self._displacement.times(t))

    def tangent(self, t: float) -> Vector2D:
        TValue.check(t)
        return self._tangent

    def curvature(self, t: float) -> float:
        TValue.check(t)
        return 0.0

    def closest_parameter(self, position: Vector2D, initial_guess: float = 0.5) -> float:
        pa = position.minus(self._start)
        mag_sq = self._displacement.magnitude() ** 2
        if mag_sq == 0.0:
            return 0.0
        return clamp(self._displacement.dot(pa) / mag_sq, 0.0, 1.0)

    @property
    def length(self) -> float:
        return FloatCallable(self._length)

    def derivative(self, t: float) -> Vector2D:
        TValue.check(t)
        return self._displacement

    def remaining_distance(self, t: float) -> float:
        TValue.check(t)
        return (1.0 - t) * self._length

    def path_completion(self, t: float) -> float:
        TValue.check(t)
        if self._length == 0.0:
            return 0.0
        return clamp(t, 0.0, 1.0)

    def parameter(self, path_completion: float) -> float:
        TValue.check(path_completion)
        return clamp(path_completion, 0.0, 1.0)

    # CamelCase aliases
    startPoint = start_point
    endPoint = end_point
    closestParameter = closest_parameter
    remainingDistance = remaining_distance
    pathCompletion = path_completion

    def __repr__(self) -> str:
        return f"Line(from={self._start} to={self._end}, length={self._length:.2f})"
