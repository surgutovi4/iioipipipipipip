from __future__ import annotations
import math
from typing import Callable, Union
from ..math.pose import Pose
from ..utils.angle import AngleUnit


class PoseFactory:
    """
    Фабрика поз (Pose) с поддержкой геометрических преобразований:
    зеркалирования (mirrorX, mirrorY), поворотов вокруг произвольной точки,
    работы в градусах/радианах и функционального маппинга координат.
    Полная эквивалентность com.pedropathing.api.PoseFactory.
    """

    def __init__(self, operation: Callable[[Pose], Pose], angle_unit: AngleUnit = AngleUnit.RADIANS):
        self._operation = operation
        self._angle_unit = angle_unit

    @classmethod
    def degrees(cls) -> PoseFactory:
        """Создает PoseFactory с углами в градусах."""
        return cls(lambda p: p, AngleUnit.DEGREES)

    @classmethod
    def radians(cls) -> PoseFactory:
        """Создает PoseFactory с углами в радианах."""
        return cls(lambda p: p, AngleUnit.RADIANS)

    def of(self, x: float, y: float, heading: float) -> Pose:
        """
        Создает Pose с заданными координатами и курсом с применением цепочки трансформаций.
        """
        raw_heading_rad = self._angle_unit.to_radians(heading)
        base_pose = Pose(x, y, raw_heading_rad)
        return self._operation(base_pose)

    def map(self, operator: Callable[[Pose], Pose]) -> PoseFactory:
        prev_op = self._operation
        return PoseFactory(lambda p: operator(prev_op(p)), self._angle_unit)

    def mirror_x(self, axis: float) -> PoseFactory:
        """Отражает позу относительно вертикальной оси X = axis."""
        return self.map(lambda p: Pose(2.0 * axis - p.x, p.y, math.pi - p.heading()))

    def mirror_y(self, axis: float) -> PoseFactory:
        """Отражает позу относительно горизонтальной оси Y = axis."""
        return self.map(lambda p: Pose(p.x, 2.0 * axis - p.y, -p.heading()))

    def rotate_around(self, center_x_or_pose: Union[float, Pose], center_y_or_angle: float, angle: float = 0.0) -> PoseFactory:
        """Поворачивает позу против часовой стрелки вокруг точки."""
        if isinstance(center_x_or_pose, Pose):
            cx = center_x_or_pose.x
            cy = center_x_or_pose.y
            ang = center_y_or_angle
        else:
            cx = float(center_x_or_pose)
            cy = float(center_y_or_angle)
            ang = float(angle)

        rads = self._angle_unit.to_radians(ang)
        cos_val = math.cos(rads)
        sin_val = math.sin(rads)

        def _rot(p: Pose) -> Pose:
            dx = p.x - cx
            dy = p.y - cy
            nx = cx + dx * cos_val - dy * sin_val
            ny = cy + dx * sin_val + dy * cos_val
            return Pose(nx, ny, p.heading() + rads)

        return self.map(_rot)

    def mirror_around_point(self, center_x_or_pose: Union[float, Pose], center_y: float = 0.0) -> PoseFactory:
        """Отражает позу относительно точки (эквивалентно повороту на 180 градусов)."""
        pi_val = self._angle_unit.from_radians(math.pi)
        if isinstance(center_x_or_pose, Pose):
            return self.rotate_around(center_x_or_pose.x, center_x_or_pose.y, pi_val)
        return self.rotate_around(center_x_or_pose, center_y, pi_val)

    def map_x(self, operator: Callable[[float], float]) -> PoseFactory:
        return self.map(lambda p: p.with_x(operator(p.x)))

    def map_y(self, operator: Callable[[float], float]) -> PoseFactory:
        return self.map(lambda p: p.with_y(operator(p.y)))

    def map_heading(self, operator: Callable[[float], float]) -> PoseFactory:
        def _mh(p: Pose) -> Pose:
            user_h = self._angle_unit.from_radians(p.heading())
            new_user_h = operator(user_h)
            return p.with_heading(self._angle_unit.to_radians(new_user_h))
        return self.map(_mh)

    # CamelCase aliases
    mirrorX = mirror_x
    mirrorY = mirror_y
    mirrorAroundPoint = mirror_around_point
    rotateAround = rotate_around
    mapX = map_x
    mapY = map_y
    mapHeading = map_heading
