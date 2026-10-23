from __future__ import annotations
from collections import deque
from typing import Deque, List, Optional
from .path import Path
from .path_segment import PathSegment
from ..math.pose import Pose
from ..config.modifier import Modifier


class PathTracker:
    """
    Отслеживает выполнение сегментов пути роботом.
    Управляет текущим активным сегментом и автоматическим применением/откатом модификаторов.
    Полная эквивалентность com.pedropathing.paths.PathTracker.
    """

    def __init__(self, path: Path):
        self._path = path
        resolved = path.get_segments()
        if not resolved:
            raise ValueError("PathTracker requires at least one path segment")

        self._segments: Deque[PathSegment] = deque(resolved)
        last = resolved[-1]
        self._end_pose = last.curve.get(1.0).to_pose(last.heading(1.0))
        self._active_modifiers: List[Modifier] = []
        self._current_index = 0

        self._transition_modifiers(self._segments[0].modifiers())

    def end_pose(self) -> Pose:
        return self._end_pose

    def advance(self) -> None:
        if not self._segments:
            raise RuntimeError("Cannot advance past last path")
        self._segments.popleft()
        self._current_index += 1
        current = self._segments[0] if self._segments else None
        self._transition_modifiers(current.modifiers() if current is not None else [])

    def current(self) -> Optional[PathSegment]:
        if not self._segments:
            return None
        return self._segments[0]

    def done(self) -> bool:
        return len(self._segments) == 0

    def remaining_paths(self) -> int:
        return len(self._segments)

    def release(self) -> None:
        self._transition_modifiers([])

    def current_index(self) -> int:
        return self._current_index

    def path(self) -> Path:
        return self._path

    def _transition_modifiers(self, next_modifiers: List[Modifier]) -> None:
        for m in reversed(self._active_modifiers):
            m.revert()

        for m in next_modifiers:
            m.apply()

        self._active_modifiers = list(next_modifiers)

    def closest_t(self, pose: Union[Pose, Any]) -> float:
        curr = self.current()
        if curr is None:
            return 1.0
        pt = pose.to_vector2d() if hasattr(pose, "to_vector2d") else pose
        return curr.curve.closest_parameter(pt)

    def update(self, pose: Optional[Union[Pose, Any]] = None) -> None:
        """Обновляет текущую позицию робота на активном сегменте пути."""
        if pose is not None:
            self._last_t = self.closest_t(pose)

    @property
    def progress(self) -> float:
        """Текущий прогресс t в диапазоне [0, 1] на активном сегменте."""
        curr = self.current()
        if curr is None:
            return 1.0
        return getattr(self, "_last_t", 0.0)

    # CamelCase aliases
    endPose = end_pose
    remainingPaths = remaining_paths
    currentIndex = current_index
    closestT = closest_t
