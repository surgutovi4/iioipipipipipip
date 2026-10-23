from __future__ import annotations
import math
from typing import List, Sequence, Union
from .curve import Curve
from .basis_matrix import BasisMatrixSupplier
from .polynomial_matrix import PolynomialMatrix
from ..math.vector import Vector
from ..math.vector2d import Vector2D, FloatCallable
from ..math.pose import Pose
from ..math.matrix import Matrix
from ..paths.t_value import TValue
from ..utils.bijective_map import BijectiveMap
from ..utils.helpers import clamp, linspace


class BezierCurve(Curve):
    """
    Параметрическая кривая Безье произвольного порядка (квадратичная, кубическая и выше).
    Основана на полиномах Бернштейна в матричном представлении с адаптивным вычислением
    длины дуги и быстрым поиском ближайшей точки методом Ньютона-Рафсона.
    Полная эквивалентность com.pedropathing.paths.curves.bezier.BezierCurve.
    """

    SUBDIVISION_TOLERANCE = 1e-5
    MAX_SUBDIVISION_DEPTH = 15
    SEARCH_LIMIT = 10

    def __init__(self, *control_points: Union[Vector2D, Pose, Sequence[Union[Vector2D, Pose]]]):
        pts: List[Vector2D] = []
        for cp in control_points:
            if isinstance(cp, (list, tuple)):
                for p in cp:
                    pts.append(p.to_vector2d() if isinstance(p, Pose) else p)
            elif isinstance(cp, Pose):
                pts.append(cp.to_vector2d())
            elif isinstance(cp, Vector2D):
                pts.append(cp)

        if len(pts) < 3:
            raise ValueError(f"Too few control points ({len(pts)}). BezierCurve requires at least 3 control points.")

        self._control_points: List[Vector2D] = pts
        self._n = len(pts)

        # Caching characteristic matrix * control points matrix
        ctrl_matrix_data = [[p.x, p.y] for p in self._control_points]
        char_matrix = BasisMatrixSupplier.get_bezier_characteristic_matrix(self._n)
        self._cached_matrix = char_matrix.times(Matrix(ctrl_matrix_data))
        self._t_matrix = PolynomialMatrix(self._n)

        # Approximate length using adaptive subdivision
        self._completion_map = BijectiveMap()
        self._approximate_length()
        self._length = self._completion_map.get(1.0)

    def _approximate_length(self) -> None:
        self._completion_map.clear()
        self._completion_map.put(0.0, 0.0)
        p0 = self.get(0.0)
        p1 = self.get(1.0)
        self._subdivide(0.0, 1.0, p0, p1, 0)

    def _subdivide(self, start_t: float, end_t: float, start_pt: Vector2D, end_pt: Vector2D, depth: int) -> None:
        mid_t = (start_t + end_t) / 2.0
        mid_pt = self.get(mid_t)

        length = start_pt.distance(end_pt)
        split_length = start_pt.distance(mid_pt) + mid_pt.distance(end_pt)

        if abs(split_length - length) < self.SUBDIVISION_TOLERANCE or depth >= self.MAX_SUBDIVISION_DEPTH:
            current_length = self._completion_map.get(start_t) + split_length
            self._completion_map.put(mid_t, self._completion_map.get(start_t) + start_pt.distance(mid_pt))
            self._completion_map.put(end_t, current_length)
            return

        self._subdivide(start_t, mid_t, start_pt, mid_pt, depth + 1)
        self._subdivide(mid_t, end_t, mid_pt, end_pt, depth + 1)

    def get(self, t: float) -> Vector2D:
        TValue.check(t)
        return self.get_derivative(0, t)

    def derivative(self, t: float) -> Vector2D:
        TValue.check(t)
        return self.get_derivative(1, t)

    def get_derivative(self, n: int, t: float) -> Vector2D:
        """Вычисляет n-ю производную кривой в точке t."""
        out_vel = Vector(self._t_matrix.get_t_matrix(n, t).times(self._cached_matrix).get_row(0))
        return Vector2D.cartesian(out_vel.get(0), out_vel.get(1))

    def curvature(self, t: float) -> float:
        TValue.check(t)
        deriv = self.derivative(t)
        second_deriv = self.get_derivative(2, t)
        mag = deriv.magnitude()
        if mag < 1e-9:
            return 0.0
        return deriv.det(second_deriv) / (mag * mag * mag)

    @property
    def length(self) -> float:
        return FloatCallable(self._length)

    def remaining_distance(self, t: float) -> float:
        TValue.check(t)
        return (1.0 - self.path_completion(t)) * self._length

    def path_completion(self, t: float) -> float:
        TValue.check(t)
        if self._length == 0.0:
            return 0.0
        return clamp(self._completion_map.interpolate_key(t) / self._length, 0.0, 1.0)

    def parameter(self, path_completion: float) -> float:
        return self._completion_map.interpolate_value(path_completion * self._length)

    def closest_parameter(self, position: Vector2D, initial_guess: float = 0.5) -> float:
        search_estimates = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, initial_guess]
        closest_dist = 1e9
        best_guess = 0.0

        for t_cand in search_estimates:
            dist = self.get(t_cand).distance_squared(position)
            if dist < closest_dist:
                closest_dist = dist
                best_guess = t_cand

        initial_guess = best_guess

        for _ in range(self.SEARCH_LIMIT):
            last_pos = self.get(initial_guess)
            first_deriv = self.derivative(initial_guess)
            second_deriv = self.get_derivative(2, initial_guess)

            delta_x = last_pos.x - position.x
            delta_y = last_pos.y - position.y
            first_derivative = 2.0 * ((delta_x * first_deriv.x) + (delta_y * first_deriv.y))
            second_derivative = 2.0 * (
                (delta_x * second_deriv.x)
                + (delta_y * second_deriv.y)
                + (first_deriv.x * first_deriv.x)
                + (first_deriv.y * first_deriv.y)
            )

            initial_guess = clamp(initial_guess - first_derivative / (second_derivative + 1e-9), 0.0, 1.0)
            if self.get(initial_guess).distance(last_pos) < 0.1:
                break

        return initial_guess

    def get_control_points(self) -> List[Vector2D]:
        return list(self._control_points)

    @property
    def control_points(self) -> List[Vector2D]:
        return list(self._control_points)

    @classmethod
    def through(cls, *points: Union[Vector2D, Pose]) -> BezierCurve:
        """
        Создает кривую Безье, гарантированно проходящую через все заданные точки (интерполяция).
        Решает систему линейных уравнений Bernstein * Result = Targets.
        """
        if len(points) == 1 and isinstance(points[0], (list, tuple)):
            points = tuple(points[0])

        if len(points) < 3:
            raise ValueError("Too few control points")

        pts = [p.to_vector2d() if isinstance(p, Pose) else p for p in points]
        n = len(pts)

        t_values = linspace(0.0, 1.0, n)
        poly_matrix = PolynomialMatrix(n)

        bernstein = poly_matrix.get_t_matrix(0, t_values).times(
            BasisMatrixSupplier.get_bezier_characteristic_matrix(n)
        )

        targets = [[p.x, p.y] for p in pts]
        result = bernstein.invert().times(Matrix(targets))

        control_points = [
            Vector2D.cartesian(result.get(i, 0), result.get(i, 1))
            for i in range(n)
        ]

        return cls(control_points)

    # CamelCase aliases
    getDerivative = get_derivative
    getControlPoints = get_control_points
    closestParameter = closest_parameter
    remainingDistance = remaining_distance
    pathCompletion = path_completion

    def __repr__(self) -> str:
        return f"BezierCurve(degree={self._n - 1}, length={self._length:.2f}, points={len(self._control_points)})"
