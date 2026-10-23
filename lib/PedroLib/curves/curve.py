from __future__ import annotations
from abc import ABC, abstractmethod
from ..math.vector2d import Vector2D
from ..paths.t_value import TValue


class Curve(ABC):
    """
    Абстрактный базовый класс параметрической кривой на плоскости (0 <= t <= 1).
    Полная совместимость с com.pedropathing.paths.curves.Curve.
    """

    @abstractmethod
    def get(self, t: float) -> Vector2D:
        """Возвращает точку на кривой по параметру t."""
        pass

    @abstractmethod
    def derivative(self, t: float) -> Vector2D:
        """Возвращает вектор первой производной dP/dt в точке t."""
        pass

    def tangent(self, t: float) -> Vector2D:
        """Возвращает нормализованный касательный вектор в точке t."""
        d = self.derivative(t)
        if d.magnitude() < 1e-9:
            return Vector2D.i_hat()
        return d.normalized()

    @abstractmethod
    def curvature(self, t: float) -> float:
        """Возвращает кривизну kappa(t) в точке t."""
        pass

    def left_normal(self, t: float) -> Vector2D:
        """Возвращает единичный вектор нормали направленный влево от направления движения (-y, x)."""
        tan = self.tangent(t)
        return Vector2D.cartesian(-tan.y, tan.x)

    @property
    @abstractmethod
    def length(self) -> float:
        """Возвращает полную длину дуги кривой."""
        pass

    def remaining_distance(self, t: float) -> float:
        """Возвращает оставшееся расстояние до конца кривой от параметра t."""
        TValue.check(t)
        return (1.0 - float(t)) * float(self.length)

    def path_completion(self, t: float) -> float:
        """Возвращает долю пройденного расстояния вдоль кривой [0, 1]."""
        l = float(self.length)
        if l <= 1e-9:
            return 0.0
        return 1.0 - self.remaining_distance(t) / l

    def parameter(self, path_completion: float) -> float:
        """Возвращает параметр t, соответствующий доле пройденного пути [0, 1]."""
        TValue.check(path_completion)
        return float(path_completion)

    @abstractmethod
    def closest_parameter(self, position: Vector2D, initial_guess: float = 0.5) -> float:
        """Находит значение параметра t на кривой, ближайшее к заданной позиции position."""
        pass

    @property
    def start_point(self) -> Vector2D:
        return self.get(0.0)

    @property
    def end_point(self) -> Vector2D:
        return self.get(1.0)

    @property
    def start_pose(self) -> Vector2D:
        return self.get(0.0)

    @property
    def end_pose(self) -> Vector2D:
        return self.get(1.0)

    def leftNormal(self, t: float) -> Vector2D:
        return self.left_normal(t)

    def remainingDistance(self, t: float) -> float:
        return self.remaining_distance(t)

    def pathCompletion(self, t: float) -> float:
        return self.path_completion(t)

    def closestParameter(self, position: Vector2D, initial_guess: float = 0.5) -> float:
        return self.closest_parameter(position, initial_guess)

    startPoint = start_point
    endPoint = end_point
    startPose = start_pose
    endPose = end_pose

