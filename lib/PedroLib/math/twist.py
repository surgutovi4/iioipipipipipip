from __future__ import annotations
import math
from typing import Union, TYPE_CHECKING
from .vector2d import Vector2D

if TYPE_CHECKING:
    from .velocity import Velocity
    from .pose import Pose
    from .vector import Vector
    from .matrix import Matrix


class Twist:
    """
    Твист робота в локальной системе координат (Robot-Centric, se(2) Lie algebra).
    vx: продольная скорость (forward)
    vy: поперечная скорость (strafe)
    omega: угловая скорость (angular velocity в рад/с)
    """

    __slots__ = ("_vx", "_vy", "_omega")

    def __init__(self, vx: float = 0.0, vy: float = 0.0, omega: float = 0.0):
        self._vx = float(vx)
        self._vy = float(vy)
        self._omega = float(omega)

    def __call__(self) -> Twist:
        """Позволяет вызывать объект как метод-геттер: twist()."""
        return self

    @staticmethod
    def zero() -> Twist:
        return Twist(0.0, 0.0, 0.0)

    @classmethod
    def from_vector(cls, vector: Vector2D) -> Twist:
        return cls(vector.x, vector.y, 0.0)

    @classmethod
    def from_pose(cls, pose: Pose) -> Twist:
        return cls(pose.x, pose.y, pose.heading)

    @staticmethod
    def riemannian_log(a: Pose, b: Pose) -> Twist:
        """Риманов логарифм между позами: a.invert().compose(b).log()."""
        return a.invert().compose(b).log()

    # CamelCase aliases
    fromVector = from_vector
    fromPose = from_pose
    riemannianLog = riemannian_log

    @property
    def vx(self) -> float:
        return self._vx

    @property
    def vy(self) -> float:
        return self._vy

    @property
    def omega(self) -> float:
        return self._omega

    @property
    def dx(self) -> float:
        return self._vx

    @property
    def dy(self) -> float:
        return self._vy

    @property
    def dtheta(self) -> float:
        return self._omega

    def to_vector2d(self) -> Vector2D:
        return Vector2D.cartesian(self._vx, self._vy)

    def to_vector(self) -> Vector:
        from .vector import Vector
        return Vector(self._vx, self._vy, self._omega)

    def to_matrix(self) -> Matrix:
        """3x3 кососимметричная матрица se(2)."""
        from .matrix import Matrix
        return Matrix([
            [0.0, -self._omega, self._vx],
            [self._omega, 0.0, self._vy],
            [0.0, 0.0, 0.0]
        ])

    def to_velocity(self, heading: float) -> Velocity:
        """Переводит локальный твист в глобальную скорость Velocity с учетом текущего угла (heading в градусах)."""
        rad = math.radians(heading)
        c = math.cos(rad)
        s = math.sin(rad)
        from .velocity import Velocity
        return Velocity(self._vx * c - self._vy * s, self._vx * s + self._vy * c, self._omega)

    def magnitude(self) -> float:
        return math.hypot(self._vx, self._vy)

    def plus(self, other: Twist) -> Twist:
        return Twist(self._vx + other._vx, self._vy + other._vy, self._omega + other._omega)

    def minus(self, other: Twist) -> Twist:
        return Twist(self._vx - other._vx, self._vy - other._vy, self._omega - other._omega)

    def times(self, scalar: Union[int, float]) -> Twist:
        return Twist(self._vx * scalar, self._vy * scalar, self._omega * scalar)

    # Operators
    def __add__(self, other: Twist) -> Twist:
        return self.plus(other)

    def __sub__(self, other: Twist) -> Twist:
        return self.minus(other)

    def __mul__(self, scalar: Union[int, float]) -> Twist:
        return self.times(float(scalar))

    def __rmul__(self, scalar: Union[int, float]) -> Twist:
        return self.times(float(scalar))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Twist):
            return abs(self._vx - other._vx) < 1e-9 and abs(self._vy - other._vy) < 1e-9 and abs(self._omega - other._omega) < 1e-9
        return False

    def __repr__(self) -> str:
        return f"Twist(forward={self._vx:.3f}, strafe={self._vy:.3f}, omega={self._omega:.3f} rad/s)"

    # CamelCase aliases
    toVector2D = to_vector2d
    toVector = to_vector
    toMatrix = to_matrix
    toVelocity = to_velocity
