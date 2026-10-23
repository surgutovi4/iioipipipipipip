from __future__ import annotations
import bisect
from typing import TypeVar, Generic, List, Callable, Sequence

T = TypeVar("T")


class PiecewiseSegment(Generic[T]):
    __slots__ = ("_start_t", "_value")

    def __init__(self, start_t: float, value: T):
        self._start_t = float(start_t)
        self._value = value

    def start_t(self) -> float:
        return self._start_t

    def value(self) -> T:
        return self._value

    # CamelCase aliases
    startT = start_t


class Piecewise(Generic[T]):
    """
    Параметрическая кусочная структура (com.pedropathing.paths.Piecewise).
    Разбивает цепочку элементов пропорционально их длинам по параметру t [0, 1].
    """

    Segment = PiecewiseSegment

    def __init__(self, get_length: Callable[[T], float], items: Sequence[T]):
        if not items:
            raise ValueError("Piecewise must have at least one item.")

        self._get_length = get_length
        self._items = list(items)
        self._total_length = sum(float(get_length(item)) for item in items)

        self._segments: List[PiecewiseSegment[T]] = []
        self._start_ts: List[float] = []

        current_t = 0.0
        for item in items:
            seg = PiecewiseSegment(current_t, item)
            self._segments.append(seg)
            self._start_ts.append(current_t)
            item_len = float(get_length(item))
            if self._total_length > 1e-12:
                current_t += item_len / self._total_length

    def get(self, t: float) -> T:
        return self.get_segment(t).value()

    def get_segment(self, t: float) -> PiecewiseSegment[T]:
        if not self._segments:
            raise ValueError("Empty piecewise")
        idx = bisect.bisect_right(self._start_ts, float(t)) - 1
        idx = max(0, min(len(self._segments) - 1, idx))
        return self._segments[idx]

    def local_t(self, t: float) -> float:
        segment = self.get_segment(t)
        seg_len = float(self._get_length(segment.value()))
        if seg_len < 1e-12:
            return 0.0
        return (float(t) - segment.start_t()) / seg_len * self._total_length

    def global_t(self, segment: PiecewiseSegment[T], local_t: float) -> float:
        seg_len = float(self._get_length(segment.value()))
        if self._total_length < 1e-12:
            return segment.start_t()
        return segment.start_t() + float(local_t) * seg_len / self._total_length

    def length(self) -> float:
        return self._total_length

    def segments(self) -> List[PiecewiseSegment[T]]:
        return list(self._segments)

    # CamelCase aliases
    localT = local_t
    globalT = global_t
    getSegment = get_segment
