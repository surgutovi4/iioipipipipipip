from __future__ import annotations
from typing import List, Optional, Sequence, TYPE_CHECKING
from .path import Path
from .path_segment import PathSegment, HeadingProvider
from .interpolator import Interpolator
from .t_value import TValue
from ..config.modifier import Modifier

if TYPE_CHECKING:
    from ..curves.curve import Curve


class AtomicPath(Path):
    """
    Элементарный путь на основе единственной кривой Curve с интерполятором ориентации.
    Полная эквивалентность com.pedropathing.paths.AtomicPath.
    """

    def __init__(
        self,
        curve: 'Curve',
        interpolator: Optional[Interpolator] = None,
        modifiers: Optional[Sequence[Modifier]] = None,
    ):
        super().__init__(curve, modifiers)
        self.interpolator = interpolator

    def has_heading(self) -> bool:
        return self.interpolator is not None

    def heading(self, t: float) -> float:
        TValue.check(t)
        if self.interpolator is None:
            raise RuntimeError("No heading interpolator set.")
        return self.interpolator.interpolate(self.curve, t)

    def _get_segments(self, parent_heading: HeadingProvider, modifiers: List[Modifier]) -> List[PathSegment]:
        combined_mods = list(modifiers) + list(self.modifiers)
        return [PathSegment(self.curve, parent_heading, combined_mods)]

    def with_heading(self, interpolator: Interpolator) -> Path:
        return AtomicPath(self.curve, interpolator, self.modifiers)

    def _with_modifiers(self, modifiers: List[Modifier]) -> Path:
        return AtomicPath(self.curve, self.interpolator, modifiers)

    def __repr__(self) -> str:
        return f"AtomicPath(curve={self.curve})"
