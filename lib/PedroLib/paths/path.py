from __future__ import annotations
from abc import ABC, abstractmethod
from typing import List, Optional, Union, Sequence, TYPE_CHECKING
from ..math.pose import Pose
from ..math.vector2d import Vector2D
from ..config.modifier import Modifier
from .interpolator import Interpolator
from .path_segment import PathSegment, HeadingProvider
from .t_value import TValue

if TYPE_CHECKING:
    from ..curves.curve import Curve


class Path(ABC):
    """
    Абстрактный класс пути робота на поле.
    Полная эквивалентность com.pedropathing.paths.Path.
    """

    def __init__(self, curve: 'Curve', modifiers: Optional[Sequence[Modifier]] = None):
        self.curve = curve
        self.modifiers: List[Modifier] = list(modifiers) if modifiers else []
        self._end_pose: Optional[Pose] = None

    @abstractmethod
    def heading(self, t: float) -> float:
        """Возвращает целевую ориентацию в радианах в точке t."""
        pass

    @abstractmethod
    def has_heading(self) -> bool:
        """Проверяет, задана ли ориентация для пути."""
        pass

    def get_segments(self) -> List[PathSegment]:
        if not self.has_heading():
            raise RuntimeError("Cannot resolve segments: path has no heading.")
        
        class _PathHeadingProvider:
            def __init__(self, path: Path):
                self._path = path
            def heading(self, t: float) -> float:
                return self._path.heading(t)

        return self._get_segments(_PathHeadingProvider(self), [])

    @abstractmethod
    def _get_segments(self, parent_heading: HeadingProvider, modifiers: List[Modifier]) -> List[PathSegment]:
        pass

    def end_pose(self) -> Pose:
        if self._end_pose is None:
            self._end_pose = self.curve.get(1.0).to_pose(self.heading(1.0))
        return self._end_pose

    def get(self, t: float) -> Pose:
        TValue.check(t)
        return self.curve.get(t).to_pose(self.heading(t))

    def set_heading(self, interpolator: Interpolator) -> Path:
        return self.with_heading(interpolator)

    @abstractmethod
    def with_heading(self, interpolator: Interpolator) -> Path:
        pass

    def with_modifiers(self, modifiers: Sequence[Modifier]) -> Path:
        return self._with_modifiers(list(modifiers))

    @abstractmethod
    def _with_modifiers(self, modifiers: List[Modifier]) -> Path:
        pass

    def with_(self, *modifiers: Union[Modifier, Sequence[Modifier]]) -> Path:
        new_mods: List[Modifier] = list(self.modifiers)
        for m in modifiers:
            if isinstance(m, (list, tuple)):
                new_mods.extend(m)
            else:
                new_mods.append(m)
        return self._with_modifiers(new_mods)

    # Shorthand alias matching Java path.with(...)
    with_mods = with_

    def constant(self, heading: Union[float, Pose]) -> Path:
        return self.with_heading(Interpolator.constant(heading))

    def linear(
        self,
        start: Union[float, Pose],
        end: Union[float, Pose],
        end_t: Optional[float] = None,
    ) -> Path:
        if end_t is None or end_t == 1.0:
            return self.with_heading(Interpolator.linear(start, end))

        start_h = start.heading() if isinstance(start, Pose) else float(start)
        end_h = end.heading() if isinstance(end, Pose) else float(end)

        piecewise = (
            Interpolator.piecewise()
            .until(end_t, Interpolator.linear(start_h, end_h))
            .until(1.0, Interpolator.constant(end_h))
        )
        return self.with_heading(piecewise)

    def tangent(self) -> Path:
        return self.with_heading(Interpolator.tangent())

    def reverse_tangent(self) -> Path:
        return self.with_heading(Interpolator.reverse_tangent())

    def facing_point(self, point: Union[Vector2D, Pose]) -> Path:
        return self.with_heading(Interpolator.facing_point(point))

    def endPose(self) -> Pose:
        return self.end_pose()

    def hasHeading(self) -> bool:
        return self.has_heading()

    def getSegments(self) -> List[PathSegment]:
        return self.get_segments()

    def reverseTangent(self) -> Path:
        return self.reverse_tangent()

    def facingPoint(self, point: Union[Vector2D, Pose]) -> Path:
        return self.facing_point(point)

