from __future__ import annotations
from typing import List, Optional, Sequence, Union, TYPE_CHECKING
from .path import Path
from .path_segment import PathSegment, HeadingProvider
from .interpolator import Interpolator
from .piecewise import Piecewise, PiecewiseSegment
from .t_value import TValue
from ..config.modifier import Modifier

if TYPE_CHECKING:
    from ..curves.curve import Curve


class CompoundPath(Path):
    """
    Составной путь, объединяющий цепочку путей в единую непрерывную траекторию.
    Полная эквивалентность com.pedropathing.paths.CompoundPath.
    """

    def __init__(
        self,
        *paths_or_args: Union[Path, Sequence[Path], Interpolator, Sequence[Modifier]],
        interpolator: Optional[Interpolator] = None,
        modifiers: Optional[Sequence[Modifier]] = None,
        _curve: Optional['Curve'] = None,
        _piecewise_paths: Optional[Piecewise[Path]] = None,
    ):
        if _curve is not None and _piecewise_paths is not None:
            super().__init__(_curve, modifiers)
            self.interpolator = interpolator
            self._paths = _piecewise_paths
            return

        # Parse arguments
        extracted_paths: List[Path] = []
        for arg in paths_or_args:
            if isinstance(arg, (list, tuple)):
                for item in arg:
                    if isinstance(item, Path):
                        extracted_paths.append(item)
            elif isinstance(arg, Path):
                extracted_paths.append(arg)

        if not extracted_paths:
            raise ValueError("Compound path must have at least one child path.")

        from ..curves.compound_curve import CompoundCurve
        compound_curve = CompoundCurve([p.curve for p in extracted_paths])
        super().__init__(compound_curve, modifiers)
        self.interpolator = interpolator
        self._paths = Piecewise(lambda p: p.curve.length(), extracted_paths)

    def heading(self, t: float) -> float:
        TValue.check(t)
        if self.interpolator is not None:
            return self.interpolator.interpolate(self.curve, t)
        return self._paths.get(t).heading(self._paths.local_t(t))

    def has_heading(self) -> bool:
        if self.interpolator is not None:
            return True
        return all(seg.value().has_heading() for seg in self._paths.segments())

    def segments(self) -> List[PiecewiseSegment[Path]]:
        return self._paths.segments()

    def _get_segments(self, parent_heading: HeadingProvider, modifiers: List[Modifier]) -> List[PathSegment]:
        combined_mods = list(modifiers) + list(self.modifiers)
        result: List[PathSegment] = []

        for segment in self._paths.segments():
            child_heading = self._convert_child_heading(parent_heading, segment)
            result.extend(segment.value()._get_segments(child_heading, combined_mods))

        return result

    def _convert_child_heading(
        self, parent_heading: HeadingProvider, segment: PiecewiseSegment[Path]
    ) -> HeadingProvider:
        total_length = self.curve.length()
        child_length = segment.value().curve.length()
        seg_start = segment.start_t()
        ratio = child_length / total_length if total_length > 1e-12 else 0.0

        class _ChildHeadingProvider:
            def heading(self, t: float) -> float:
                return parent_heading.heading(seg_start + t * ratio)

        return _ChildHeadingProvider()

    def with_heading(self, interpolator: Interpolator) -> Path:
        return CompoundPath(
            interpolator=interpolator,
            modifiers=self.modifiers,
            _curve=self.curve,
            _piecewise_paths=self._paths,
        )

    def _with_modifiers(self, modifiers: List[Modifier]) -> Path:
        return CompoundPath(
            interpolator=self.interpolator,
            modifiers=modifiers,
            _curve=self.curve,
            _piecewise_paths=self._paths,
        )

    def __repr__(self) -> str:
        return f"CompoundPath(paths={len(self._paths.segments())}, total_length={self.curve.length():.2f})"
