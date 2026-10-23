from __future__ import annotations
from typing import TypeVar, Generic, Tuple

T = TypeVar("T")
U = TypeVar("U")


class Pair(Generic[T, U]):
    """Пара значений (аналог Pair<T, U> из PedroPathing)."""

    __slots__ = ("_first", "_second")

    def __init__(self, first: T, second: U):
        self._first = first
        self._second = second

    @classmethod
    def of(cls, first: T, second: U) -> Pair[T, U]:
        return cls(first, second)

    @property
    def first(self) -> T:
        return self._first

    @property
    def second(self) -> U:
        return self._second

    def __iter__(self):
        yield self._first
        yield self._second

    def __getitem__(self, idx: int):
        if idx == 0:
            return self._first
        elif idx == 1:
            return self._second
        raise IndexError("Pair index out of range (0 or 1)")

    def __repr__(self) -> str:
        return f"Pair({self._first!r}, {self._second!r})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Pair):
            return self._first == other._first and self._second == other._second
        if isinstance(other, tuple) and len(other) == 2:
            return self._first == other[0] and self._second == other[1]
        return False
