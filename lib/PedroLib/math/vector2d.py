from __future__ import annotations
import math
from typing import Tuple, Union, TYPE_CHECKING

if TYPE_CHECKING:
    from .pose import Pose
    from .velocity import Velocity
    from .twist import Twist
    from .vector import Vector
    from .matrix import Matrix


class FloatCallable(float):
    """
    Число типа float, поддерживающее как доступ в виде атрибута (v.x),
    так и вызов в виде метода (v.x()), для 100% совместимости с Java FTC API.
    """
    def __call__(self) -> float:
        return float(self)


class Vector2D:
    """
    Двумерный вектор с поддержкой декартовых и полярных координат,
    скалярного и псевдоскалярного (det) произведений, поворота, проекций
    и матричных преобразований (полная совместимость с com.pedropathing.math.Vector2D).
    """

    __slots__ = ("_x", "_y")

    def __init__(self, x: float = 0.0, y: float = 0.0):
        self._x = float(x)
        self._y = float(y)

    def __call__(self) -> Vector2D:
        """Позволяет использовать объект и как свойство, и как метод (getter)."""
        return self

    @classmethod
    def cartesian(cls, x: float, y: float) -> Vector2D:
        return cls(x, y)

    @classmethod
    def polar(cls, magnitude: float, theta: float) -> Vector2D:
        return cls(magnitude * math.cos(theta), magnitude * math.sin(theta))

    @classmethod
    def unit(cls, angle_rad: float) -> Vector2D:
        return cls.polar(1.0, angle_rad)

    @classmethod
    def zero(cls) -> Vector2D:
        return cls(0.0, 0.0)

    @classmethod
    def i_hat(cls) -> Vector2D:
        return cls(1.0, 0.0)

    @classmethod
    def j_hat(cls) -> Vector2D:
        return cls(0.0, 1.0)

    # CamelCase classmethods
    iHat = i_hat
    jHat = j_hat

    @property
    def x(self) -> float:
        return FloatCallable(self._x)

    @property
    def y(self) -> float:
        return FloatCallable(self._y)

    @property
    def magnitude(self) -> float:
        return FloatCallable(math.hypot(self._x, self._y))

    @property
    def magnitude_squared(self) -> float:
        return FloatCallable(self._x * self._x + self._y * self._y)

    magnitudeSquared = magnitude_squared

    def normalized(self) -> Vector2D:
        mag = self.magnitude()
        if mag < 1e-9:
            raise ValueError("Невозможно нормализовать нулевой вектор (magnitude < 1e-9).")
        return Vector2D(self._x / mag, self._y / mag)

    def dot(self, other: Vector2D) -> float:
        return self._x * other._x + self._y * other._y

    def det(self, other: Vector2D) -> float:
        """2D косое / псевдоскалярное произведение (x1*y2 - y1*x2)."""
        return self._x * other._y - self._y * other._x

    def rotate(self, angle_rad: float) -> Vector2D:
        c = math.cos(angle_rad)
        s = math.sin(angle_rad)
        return Vector2D(self._x * c - self._y * s, self._x * s + self._y * c)

    def project_onto(self, other: Vector2D) -> Vector2D:
        denom = other.magnitude_squared()
        if denom < 1e-12:
            return Vector2D.zero()
        return other * (self.dot(other) / denom)

    @property
    def theta(self) -> float:
        """Угол вектора в радианах [-pi, pi]."""
        if self.is_zero():
            return FloatCallable(0.0)
        return FloatCallable(math.atan2(self._y, self._x))

    def distance(self, other: Vector2D) -> float:
        return math.hypot(self._x - other._x, self._y - other._y)

    def distance_squared(self, other: Vector2D) -> float:
        dx = self._x - other._x
        dy = self._y - other._y
        return dx * dx + dy * dy

    def is_zero(self, tol: float = 1e-9) -> bool:
        return self.magnitude_squared() < (tol * tol)

    def hadamard_product(self, other: Vector2D) -> Vector2D:
        """Поэлементное произведение (Hadamard)."""
        return Vector2D(self._x * other._x, self._y * other._y)

    def element_division(self, other: Vector2D) -> Vector2D:
        """Поэлементное деление."""
        return Vector2D(self._x / other._x, self._y / other._y)

    def perpendicular_left(self) -> Vector2D:
        """Левая нормаль (-y, x)."""
        return Vector2D(-self._y, self._x)

    def to_body_frame(self, heading_deg: float) -> Vector2D:
        """Переводит вектор из мировой системы в систему координат робота (угол в градусах)."""
        return self.rotate(-math.radians(heading_deg))

    def to_world_frame(self, heading_deg: float) -> Vector2D:
        """Переводит вектор из системы робота в мировую систему (угол в градусах)."""
        return self.rotate(math.radians(heading_deg))

    def abs(self) -> Vector2D:
        return Vector2D(abs(self._x), abs(self._y))

    def angle_to(self, other: Vector2D) -> float:
        if self.is_zero() or other.is_zero():
            raise ValueError("Невозможно вычислить угол к или от нулевого вектора.")
        cos_theta = self.dot(other) / (self.magnitude() * other.magnitude())
        cos_theta = max(-1.0, min(1.0, cos_theta))
        return math.acos(cos_theta)

    def to_vector(self) -> Vector:
        from .vector import Vector
        return Vector(self._x, self._y)

    def transform(self, m: Matrix) -> Vector2D:
        return self.to_vector().transform(m).to_vector2d()

    def quadratic_form(self, m: Matrix) -> float:
        return self.dot(self.transform(m))

    def to_tuple(self) -> Tuple[float, float]:
        return (self._x, self._y)

    def to_pose(self, heading: float = 0.0) -> Pose:
        from .pose import Pose
        return Pose(self._x, self._y, heading)

    def to_velocity(self, omega: float = 0.0) -> Velocity:
        from .velocity import Velocity
        return Velocity(self._x, self._y, omega)

    def to_twist(self, omega: float = 0.0) -> Twist:
        from .twist import Twist
        return Twist(self._x, self._y, omega)

    def plus(self, other: Vector2D) -> Vector2D:
        return Vector2D(self._x + other._x, self._y + other._y)

    def minus(self, other: Vector2D) -> Vector2D:
        return Vector2D(self._x - other._x, self._y - other._y)

    def times(self, scalar: float) -> Vector2D:
        return Vector2D(self._x * scalar, self._y * scalar)

    def div(self, scalar: float) -> Vector2D:
        return Vector2D(self._x / scalar, self._y / scalar)

    # Operators
    def __add__(self, other: Vector2D) -> Vector2D:
        return self.plus(other)

    def __sub__(self, other: Vector2D) -> Vector2D:
        return self.minus(other)

    def __mul__(self, scalar: Union[int, float]) -> Vector2D:
        return self.times(float(scalar))

    def __rmul__(self, scalar: Union[int, float]) -> Vector2D:
        return self.times(float(scalar))

    def __truediv__(self, scalar: Union[int, float]) -> Vector2D:
        return self.div(float(scalar))

    def __neg__(self) -> Vector2D:
        return Vector2D(-self._x, -self._y)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Vector2D):
            return abs(self._x - other._x) < 1e-9 and abs(self._y - other._y) < 1e-9
        return False

    def __repr__(self) -> str:
        return f"Vector2D(x={self._x:.4f}, y={self._y:.4f})"

    # CamelCase aliases
    magnitudeSquared = magnitude_squared
    distanceSquared = distance_squared
    projectOnto = project_onto
    isZero = is_zero
    hadamardProduct = hadamard_product
    elementDivision = element_division
    perpendicularLeft = perpendicular_left
    toBodyFrame = to_body_frame
    toWorldFrame = to_world_frame
    angleTo = angle_to
    toVector = to_vector
    quadraticForm = quadratic_form
    toPose = to_pose
    toVelocity = to_velocity
    toTwist = to_twist
