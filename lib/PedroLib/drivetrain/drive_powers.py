from __future__ import annotations
import math
from ..math.vector2d import FloatCallable


class DrivePowers:
    """
    Тройка мощностей управления роботом:
    forward: продольное движение (вперед +1.0 / назад -1.0)
    strafe: поперечное движение (вправо +1.0 / влево -1.0)
    turn: вращение (против часовой +1.0 / по часовой -1.0)
    Полная эквивалентность com.pedropathing.drivetrain.DrivePowers.
    """

    __slots__ = ("_forward", "_strafe", "_turn")

    def __init__(self, forward: float = 0.0, strafe: float = 0.0, turn: float = 0.0):
        self._forward = float(forward)
        self._strafe = float(strafe)
        self._turn = float(turn)

    @staticmethod
    def zero() -> DrivePowers:
        return DrivePowers(0.0, 0.0, 0.0)

    @property
    def forward(self) -> float:
        return FloatCallable(self._forward)

    @property
    def strafe(self) -> float:
        return FloatCallable(self._strafe)

    @property
    def turn(self) -> float:
        return FloatCallable(self._turn)

    def plus(self, other: DrivePowers) -> DrivePowers:
        return DrivePowers(self._forward + other._forward, self._strafe + other._strafe, self._turn + other._turn)

    def times(self, scalar: float) -> DrivePowers:
        return DrivePowers(self._forward * scalar, self._strafe * scalar, self._turn * scalar)

    def magnitude(self) -> float:
        return math.hypot(self._forward, self._strafe)

    def is_zero(self, tol: float = 1e-6) -> bool:
        return abs(self._forward) < tol and abs(self._strafe) < tol and abs(self._turn) < tol

    def __add__(self, other: DrivePowers) -> DrivePowers:
        return self.plus(other)

    def __mul__(self, scalar: float) -> DrivePowers:
        return self.times(scalar)

    def __repr__(self) -> str:
        return f"DrivePowers(forward={self._forward:.3f}, strafe={self._strafe:.3f}, turn={self._turn:.3f})"
