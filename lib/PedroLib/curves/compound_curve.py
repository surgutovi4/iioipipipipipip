from __future__ import annotations
from typing import List, Sequence, Union
from .curve import Curve
from ..math.vector2d import Vector2D, FloatCallable
from ..paths.piecewise import Piecewise, PiecewiseSegment
from ..paths.t_value import TValue


class CompoundCurve(Curve):
    """
    Составная кривая, объединяющая несколько кривых (Line, BezierCurve, CompoundCurve)
    в единую непрерывную траекторию с параметризацией t in [0, 1].
    Использует Piecewise[Curve].
    Полная эквивалентность com.pedropathing.paths.curves.CompoundCurve.
    """

    def __init__(self, *curves: Union[Curve, Sequence[Curve]]):
        curve_list: List[Curve] = []
        for c in curves:
            if isinstance(c, (list, tuple)):
                curve_list.extend(c)
            else:
                curve_list.append(c)

        if not curve_list:
            raise ValueError("Compound curve must have at least one curve.")

        self._curves = Piecewise(lambda c: c.length(), curve_list)

    def get(self, t: float) -> Vector2D:
        TValue.check(t)
        curve = self._curves.get(t)
        local_t = self._curves.local_t(t)
        return curve.get(local_t)

    def closest_parameter(self, position: Vector2D, initial_guess: float = 0.5) -> float:
        best_t = 0.0
        best_distance = float('inf')
        guess_segment = self._curves.get_segment(initial_guess)

        for segment in self._curves.segments():
            curve = segment.value()
            local_guess = self._curves.local_t(initial_guess) if segment is guess_segment else 0.5
            local_t = curve.closest_parameter(position, local_guess)

            point = curve.get(local_t)
            distance = point.distance(position)

            if distance < best_distance:
                best_distance = distance
                best_t = self._curves.global_t(segment, local_t)

        return best_t

    @property
    def length(self) -> float:
        return FloatCallable(self._curves.length)

    def remaining_distance(self, t: float) -> float:
        TValue.check(t)
        return self._curves.length() - self._distance_at(t)

    def parameter(self, path_completion: float) -> float:
        return self.get_t_from_distance(path_completion * self.length())

    def _distance_at(self, t: float) -> float:
        distance_traveled = 0.0
        cumulative_length = 0.0
        total_length = self._curves.length()

        for segment in self._curves.segments():
            curve = segment.value()
            curve_length = curve.length()
            if total_length > 1e-12:
                current_t = cumulative_length / total_length
                next_t = (cumulative_length + curve_length) / total_length
            else:
                current_t = 0.0
                next_t = 1.0

            if t <= current_t:
                break
            elif t >= next_t:
                distance_traveled += curve_length
            else:
                local_t = self._curves.local_t(t)
                distance_traveled += curve_length - curve.remaining_distance(local_t)
                break

            cumulative_length += curve_length

        return distance_traveled

    def get_t_from_distance(self, distance: float) -> float:
        if distance <= 0.0:
            return 0.0
        if distance >= self.length():
            return 1.0

        remaining = distance
        for segment in self._curves.segments():
            curve = segment.value()
            curve_length = curve.length()
            if remaining <= curve_length:
                if curve_length > 1e-12:
                    local_t = curve.parameter(remaining / curve_length)
                else:
                    local_t = 0.0
                return self._curves.global_t(segment, local_t)
            remaining -= curve_length

        return 1.0

    def tangent(self, t: float) -> Vector2D:
        TValue.check(t)
        return self._curves.get(t).tangent(self._curves.local_t(t))

    def derivative(self, t: float) -> Vector2D:
        TValue.check(t)
        return self._curves.get(t).derivative(self._curves.local_t(t))

    def curvature(self, t: float) -> float:
        TValue.check(t)
        return self._curves.get(t).curvature(self._curves.local_t(t))

    # CamelCase aliases
    closestParameter = closest_parameter
    remainingDistance = remaining_distance
    getTFromDistance = get_t_from_distance

    def __repr__(self) -> str:
        return f"CompoundCurve(segments={len(self._curves.segments())}, total_length={self.length():.2f})"
