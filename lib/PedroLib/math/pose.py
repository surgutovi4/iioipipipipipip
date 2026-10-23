from __future__ import annotations
import math
from typing import Tuple, Union, Optional, TYPE_CHECKING
from .vector2d import Vector2D, FloatCallable
from ..utils.angle import Angle

if TYPE_CHECKING:
    from .velocity import Velocity
    from .twist import Twist
    from .matrix import Matrix


class Pose:
    """
    Поза робота на плоскости: (x, y, heading).
    Вся библиотека PedroLib работает в миллиметрах (x, y в мм) и градусах (heading в градусах [0, 360)).
    Полная математическая модель Lie Group SE(2) (exp, log, compose, invert)
    из com.pedropathing.math.Pose с прозрачным пересчетом градусов.
    """

    __slots__ = ("_x", "_y", "_heading")

    def __init__(self, x: float = 0.0, y: float = 0.0, heading: float = 0.0):
        self._x = float(x)
        self._y = float(y)
        self._heading = Angle.normalize_deg(float(heading))

    def __call__(self) -> Pose:
        """Позволяет вызывать позу как getter: pose()."""
        return self

    @classmethod
    def from_degrees(cls, x: float, y: float, heading_deg: float) -> Pose:
        """Создает позу с углом, заданным в градусах."""
        return cls(x, y, heading_deg)

    @classmethod
    def from_radians(cls, x: float, y: float, heading_rad: float) -> Pose:
        """Создает позу с углом, заданным в радианах."""
        return cls(x, y, math.degrees(heading_rad))

    @staticmethod
    def zero() -> Pose:
        return Pose(0.0, 0.0, 0.0)

    @property
    def x(self) -> float:
        return FloatCallable(self._x)

    @property
    def y(self) -> float:
        return FloatCallable(self._y)

    @property
    def heading(self) -> float:
        """Ориентация в градусах [0, 360). Поддерживает p.heading и p.heading()."""
        return FloatCallable(self._heading)

    @property
    def heading_deg(self) -> float:
        """Ориентация в градусах [0, 360)."""
        return FloatCallable(self._heading)

    @property
    def heading_signed_deg(self) -> float:
        """Ориентация в градусах со знаком [-180, 180)."""
        return FloatCallable(Angle.normalize_signed_deg(self._heading))

    @property
    def heading_rad(self) -> float:
        """Ориентация в радианах [0, 2*pi)."""
        return FloatCallable(math.radians(self._heading))

    @property
    def heading_signed(self) -> float:
        """Ориентация в радианах со знаком [-pi, pi)."""
        return FloatCallable(math.radians(Angle.normalize_signed_deg(self._heading)))

    def with_x(self, x: float) -> Pose:
        return Pose(x, self._y, self._heading)

    def with_y(self, y: float) -> Pose:
        return Pose(self._x, y, self._heading)

    def with_heading(self, heading_deg: float) -> Pose:
        return Pose(self._x, self._y, heading_deg)

    def with_heading_deg(self, heading_deg: float) -> Pose:
        return Pose(self._x, self._y, heading_deg)

    def with_heading_rad(self, heading_rad: float) -> Pose:
        return Pose(self._x, self._y, math.degrees(heading_rad))

    def to_vector2d(self) -> Vector2D:
        return Vector2D.cartesian(self._x, self._y)

    def to_matrix(self) -> Matrix:
        from .matrix import Matrix
        return Matrix.create_transformation(self._x, self._y, math.radians(self._heading))

    def to_tuple(self) -> Tuple[float, float, float]:
        return (self._x, self._y, self._heading)

    def to_tuple_deg(self) -> Tuple[float, float, float]:
        return (self._x, self._y, self._heading)

    def to_tuple_rad(self) -> Tuple[float, float, float]:
        return (self._x, self._y, math.radians(self._heading))

    @staticmethod
    def interpolate(lower: Pose, upper: Pose, ratio: float) -> Pose:
        """
        Интерполирует между двумя позами.
        Угол интерполируется в градусах по кратчайшей дуге окружности.
        """
        x = lower._x + ratio * (upper._x - lower._x)
        y = lower._y + ratio * (upper._y - lower._y)
        h_diff = Angle.error_deg(lower._heading, upper._heading)
        h = Angle.normalize_deg(lower._heading + ratio * h_diff)
        return Pose(x, y, h)

    def _exp_impl(self, delta: Union[Velocity, Twist], time: float = 1.0) -> Pose:
        """
        Экспоненциальное отображение Lie algebra -> Lie group SE(2).
        Поддерживает как Velocity, так и Twist.
        """
        from .velocity import Velocity
        from .twist import Twist

        if isinstance(delta, Velocity):
            omega_deg = delta.omega
            return Pose(
                self._x + delta.vx * time,
                self._y + delta.vy * time,
                Angle.normalize_deg(self._heading + omega_deg * time),
            )

        # Twist в локальной системе координат робота
        h_rad = math.radians(self._heading)
        theta_deg = delta.omega * time
        theta_rad = math.radians(theta_deg)

        if abs(theta_rad) < 1e-9:
            vel = delta.to_velocity(h_rad)
            return Pose(
                self._x + vel.vx * time,
                self._y + vel.vy * time,
                Angle.normalize_deg(self._heading + theta_deg),
            )

        sin_t = math.sin(theta_rad)
        cos_t = math.cos(theta_rad)
        local_deltas = Vector2D.cartesian(
            (sin_t * delta.vx - (1.0 - cos_t) * delta.vy) / theta_rad,
            ((1.0 - cos_t) * delta.vx + sin_t * delta.vy) / theta_rad,
        )
        global_deltas = local_deltas.rotate(h_rad)
        return Pose(
            self._x + global_deltas.x,
            self._y + global_deltas.y,
            Angle.normalize_deg(self._heading + theta_deg),
        )

    class _ExpDescriptor:
        def __get__(self, instance, owner):
            if instance is None:
                def _static_exp(delta: Union[Velocity, Twist], time: float = 1.0) -> Pose:
                    return owner.zero()._exp_impl(delta, time)
                return _static_exp
            def _inst_exp(delta: Union[Velocity, Twist], time: float = 1.0) -> Pose:
                return instance._exp_impl(delta, time)
            return _inst_exp

    exp = _ExpDescriptor()

    def compose(self, other: Pose) -> Pose:
        """
        Композиция движений SE(2):
        трансляция `other` вращается на текущий heading и добавляется к (x, y).
        """
        rot_rad = math.radians(self._heading)
        trans = other.to_vector2d().rotate(rot_rad)
        return Pose(self._x + trans.x, self._y + trans.y, Angle.normalize_deg(self._heading + other.heading))

    def invert(self) -> Pose:
        """Обратная поза в группе SE(2)."""
        rot_rad = -math.radians(self._heading)
        inv_trans = Vector2D.cartesian(-self._x, -self._y).rotate(rot_rad)
        return Pose(inv_trans.x, inv_trans.y, Angle.normalize_deg(-self._heading))

    def log(self) -> Twist:
        """
        Логарифмическое отображение SE(2) -> Lie algebra se(2) (Twist).
        """
        from .twist import Twist
        h_deg_signed = Angle.normalize_signed_deg(self._heading)
        h_rad = math.radians(h_deg_signed)

        if abs(h_rad) < 1e-6:
            return Twist(self._x, self._y, h_deg_signed)

        a = math.sin(h_rad) / h_rad
        b = (1.0 - math.cos(h_rad)) / h_rad
        denom = a * a + b * b
        if denom < 1e-12:
            return Twist(self._x, self._y, h_deg_signed)

        vx = (a * self._x + b * self._y) / denom
        vy = (-b * self._x + a * self._y) / denom
        return Twist(vx, vy, h_deg_signed)

    # Арифметика позы
    def plus(self, other: Pose) -> Pose:
        return Pose(self._x + other._x, self._y + other._y, Angle.normalize_deg(self._heading + other._heading))

    def minus(self, other: Pose) -> Pose:
        return Pose(self._x - other._x, self._y - other._y, Angle.normalize_deg(self._heading - other._heading))

    def times(self, scalar: float) -> Pose:
        return Pose(self._x * scalar, self._y * scalar, Angle.normalize_deg(self._heading * scalar))

    def div(self, scalar: float) -> Pose:
        if scalar == 0:
            raise ZeroDivisionError("Деление позы на ноль.")
        return Pose(self._x / scalar, self._y / scalar, Angle.normalize_deg(self._heading / scalar))

    def distance(self, other: Pose) -> float:
        return math.hypot(self._x - other._x, self._y - other._y)

    def heading_difference(self, other: Pose) -> float:
        """Разница курсов в градусах [-180, 180)."""
        return Angle.error_deg(self._heading, other._heading)

    def __add__(self, other: Pose) -> Pose:
        return self.plus(other)

    def __sub__(self, other: Pose) -> Pose:
        return self.minus(other)

    def __mul__(self, scalar: float) -> Pose:
        return self.times(scalar)

    def __truediv__(self, scalar: float) -> Pose:
        return self.div(scalar)

    def __repr__(self) -> str:
        return f"Pose(x={self._x:.2f} mm, y={self._y:.2f} mm, heading={self._heading:.2f}°)"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Pose):
            return False
        return (
            abs(self._x - other._x) < 1e-6
            and abs(self._y - other._y) < 1e-6
            and abs(Angle.error_deg(self._heading, other._heading)) < 1e-4
        )

    # CamelCase aliases
    fromDegrees = from_degrees
    fromRadians = from_radians
    withX = with_x
    withY = with_y
    withHeading = with_heading
    withHeadingDeg = with_heading_deg
    withHeadingRad = with_heading_rad
    toVector2D = to_vector2d
    toMatrix = to_matrix
    headingDeg = heading_deg
    headingRad = heading_rad
    headingSigned = heading_signed
    headingSignedDeg = heading_signed_deg
    headingDifference = heading_difference
