from __future__ import annotations
import math
from typing import Union, TYPE_CHECKING
from .vector2d import Vector2D

if TYPE_CHECKING:
    from .twist import Twist
    from .vector import Vector
    from .matrix import Matrix
    from .pose import Pose


class Velocity:
    """
    Вектор линейной и угловой скорости в глобальной системе координат (Field-Centric).
    vx, vy: линейная скорость по осям X и Y (мм/с или ед/с).
    omega: угловая скорость (рад/с).
    """

    __slots__ = ("_vx", "_vy", "_omega")

    def __init__(self, vx: float = 0.0, vy: float = 0.0, omega: float = 0.0):
        self._vx = float(vx)
        self._vy = float(vy)
        self._omega = float(omega)

    def __call__(self) -> Velocity:
        """Позволяет вызывать объект как метод-геттер: velocity()."""
        return self

    @staticmethod
    def zero() -> Velocity:
        return Velocity(0.0, 0.0, 0.0)

    @classmethod
    def from_vector(cls, vector: Vector2D) -> Velocity:
        return cls(vector.x, vector.y, 0.0)

    @classmethod
    def from_pose(cls, pose: Pose) -> Velocity:
        return cls(pose.x, pose.y, pose.heading)

    # CamelCase classmethods
    fromVector = from_vector
    fromPose = from_pose

    @property
    def vx(self) -> float:
        return self._vx

    @property
    def vy(self) -> float:
        return self._vy

    @property
    def omega(self) -> float:
        return self._omega

    def to_twist(self, heading: float) -> Twist:
        """Переводит глобальную скорость в локальный твист робота (heading в градусах)."""
        rad = math.radians(heading)
        c = math.cos(rad)
        s = math.sin(rad)
        from .twist import Twist
        return Twist(self._vx * c + self._vy * s, -self._vx * s + self._vy * c, self._omega)

    def to_vector2d(self) -> Vector2D:
        return Vector2D.cartesian(self._vx, self._vy)

    def to_vector(self) -> Vector:
        from .vector import Vector
        return Vector(self._vx, self._vy, self._omega)

    def to_matrix(self) -> Matrix:
        from .matrix import Matrix
        return Matrix([
            [0.0, -self._omega, self._vx],
            [self._omega, 0.0, self._vy],
            [0.0, 0.0, 0.0]
        ])

    def scale(self, time: float) -> Velocity:
        return Velocity(self._vx * time, self._vy * time, self._omega * time)

    def magnitude(self) -> float:
        return math.hypot(self._vx, self._vy)

    def rotate(self, angle_rad: float) -> Velocity:
        vec = self.to_vector2d().rotate(angle_rad)
        return Velocity(vec.x, vec.y, self._omega)

    def plus(self, other: Velocity) -> Velocity:
        return Velocity(self._vx + other._vx, self._vy + other._vy, self._omega + other._omega)

    def minus(self, other: Velocity) -> Velocity:
        return Velocity(self._vx - other._vx, self._vy - other._vy, self._omega - other._omega)

    def times(self, scalar: Union[int, float]) -> Velocity:
        return Velocity(self._vx * scalar, self._vy * scalar, self._omega * scalar)

    # Operators
    def __add__(self, other: Velocity) -> Velocity:
        return self.plus(other)

    def __sub__(self, other: Velocity) -> Velocity:
        return self.minus(other)

    def __mul__(self, scalar: Union[int, float]) -> Velocity:
        return self.times(float(scalar))

    def __rmul__(self, scalar: Union[int, float]) -> Velocity:
        return self.times(float(scalar))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Velocity):
            return abs(self._vx - other._vx) < 1e-9 and abs(self._vy - other._vy) < 1e-9 and abs(self._omega - other._omega) < 1e-9
        return False

    def __repr__(self) -> str:
        return f"Velocity(vx={self._vx:.3f}, vy={self._vy:.3f}, omega={self._omega:.3f} rad/s)"

    # CamelCase aliases
    toTwist = to_twist
    toVector2D = to_vector2d
    toVector = to_vector
    toMatrix = to_matrix
