from __future__ import annotations
from typing import List, Sequence, Union, Optional, Any, TYPE_CHECKING
from .path import Path
from .atomic_path import AtomicPath
from .compound_path import CompoundPath
from ..math.pose import Pose
from ..math.vector2d import Vector2D
from .interpolator import Interpolator

if TYPE_CHECKING:
    from ..curves.curve import Curve


class Paths:
    """
    Фабрика путей (API) для быстрого и наглядного создания траекторий движения.
    Полная эквивалентность com.pedropathing.api.Paths.
    """

    @staticmethod
    def path(*args: Union[Path, 'Curve', Sequence[Path]]) -> Path:
        """
        Создает путь:
        - Если передан Curve -> AtomicPath
        - Если переданы Path... -> CompoundPath
        """
        from ..curves.curve import Curve
        if len(args) == 1 and isinstance(args[0], Curve):
            return AtomicPath(args[0], interpolator=Interpolator.tangent())
        return CompoundPath(*args)

    @staticmethod
    def line(
        start: Union[Vector2D, Pose],
        end: Union[Vector2D, Pose],
        heading_interpolator: Optional[Any] = None,
    ) -> Path:
        """Создает прямой отрезок пути между start и end с автоматическим интерполятором ориентации."""
        from ..curves.line import Line
        if heading_interpolator is None:
            if isinstance(start, Pose) and isinstance(end, Pose):
                heading_interpolator = Interpolator.linear(start.heading, end.heading)
            else:
                heading_interpolator = Interpolator.tangent()

        p = AtomicPath(Line(start, end), interpolator=heading_interpolator)
        return p

    @staticmethod
    def curve(*args: Any, heading_interpolator: Optional[Any] = None) -> Path:
        """
        Создает путь по кривой Безье с заданными контрольными точками
        или из уже готовой кривой Curve.
        """
        from ..curves.curve import Curve
        from ..curves.bezier import BezierCurve

        interpolator = heading_interpolator
        pts = []
        for a in args:
            if isinstance(a, Curve):
                pts = [a]
            elif isinstance(a, Interpolator) or hasattr(a, "interpolate"):
                interpolator = a
            else:
                pts.append(a)

        if len(pts) == 1 and isinstance(pts[0], (list, tuple)):
            pts = list(pts[0])

        if len(pts) == 1 and isinstance(pts[0], Curve):
            curve_obj = pts[0]
        else:
            curve_obj = BezierCurve(*pts)

        if interpolator is None:
            if pts and isinstance(pts[0], Pose) and isinstance(pts[-1], Pose):
                interpolator = Interpolator.linear(pts[0].heading, pts[-1].heading)
            else:
                interpolator = Interpolator.tangent()

        return AtomicPath(curve_obj, interpolator=interpolator)

    @staticmethod
    def through(*waypoints: Any, heading_interpolator: Optional[Any] = None) -> Path:
        """
        Создает путь по гладкой кривой Безье, гарантированно проходящей через ВСЕ указанные путевые точки.
        Если точек 2 - создается прямая линия.
        """
        from ..curves.bezier import BezierCurve

        interpolator = heading_interpolator
        pts = []
        for a in waypoints:
            if isinstance(a, Interpolator) or hasattr(a, "interpolate"):
                interpolator = a
            else:
                pts.append(a)

        if len(pts) == 1 and isinstance(pts[0], (list, tuple)):
            pts = list(pts[0])

        if len(pts) == 2:
            return Paths.line(pts[0], pts[1], heading_interpolator=interpolator)

        curve_obj = BezierCurve.through(*pts)
        if interpolator is None:
            if pts and isinstance(pts[0], Pose) and isinstance(pts[-1], Pose):
                interpolator = Interpolator.linear(pts[0].heading, pts[-1].heading)
            else:
                interpolator = Interpolator.tangent()

        return AtomicPath(curve_obj, interpolator=interpolator)
