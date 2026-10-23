from __future__ import annotations
from typing import Callable, List, Optional, Protocol, Union, TYPE_CHECKING
from ..math.pose import Pose
from ..config.modifier import Modifier
from .t_value import TValue

if TYPE_CHECKING:
    from ..curves.curve import Curve


class HeadingProvider(Protocol):
    def heading(self, t: float) -> float:
        ...


class _FunctionHeadingProvider:
    def __init__(self, func: Callable[[float], float]):
        self._func = func

    def heading(self, t: float) -> float:
        return self._func(t)


class PathSegment:
    """
    Элементарный сегмент пути.
    Полная эквивалентность com.pedropathing.paths.PathSegment.
    """

    HeadingProvider = HeadingProvider

    def __init__(
        self,
        curve: 'Curve',
        heading: Union[HeadingProvider, Callable[[float], float]],
        modifiers: Optional[List[Modifier]] = None,
    ):
        self.curve = curve
        if callable(heading) and not hasattr(heading, "heading"):
            self._heading: HeadingProvider = _FunctionHeadingProvider(heading)
        else:
            self._heading = heading  # type: ignore

        self._modifiers: List[Modifier] = list(modifiers) if modifiers else []
        self._end_pose = self.curve.get(1.0).to_pose(self._heading.heading(1.0))

    def heading(self, t: float) -> float:
        TValue.check(t)
        return self._heading.heading(t)

    def get(self, t: float) -> Pose:
        TValue.check(t)
        return self.curve.get(t).to_pose(self.heading(t))

    def modifiers(self) -> List[Modifier]:
        return list(self._modifiers)

    def end_pose(self) -> Pose:
        return self._end_pose

    # CamelCase / property aliases
    endPose = end_pose

    @property
    def endPoseProp(self) -> Pose:
        return self._end_pose

    def __repr__(self) -> str:
        return f"PathSegment(curve={self.curve}, end_pose={self._end_pose})"
