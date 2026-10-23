from __future__ import annotations
from typing import TypeVar, Generic, Callable, List, Any

T = TypeVar("T")


class Memoize(Generic[T]):
    """
    Мемоизированный поставщик значения (Supplier).
    Пересчитывает значение только тогда, когда изменилась хотя бы одна из зависимостей.
    """

    def __init__(self, supplier: Callable[[], T], dependencies: List[Callable[[], Any]]):
        if not dependencies:
            raise ValueError("Memoize требует хотя бы одну зависимость")
        self._supplier = supplier
        self._dependencies = list(dependencies)
        self._cached_value: Any = None
        self._cached_deps: List[Any] = []
        self._has_cached = False

    @classmethod
    def memo(cls, supplier: Callable[[], T], *dependencies: Callable[[], Any]) -> Memoize[T]:
        return cls(supplier, list(dependencies))

    def get(self) -> T:
        current_deps = [dep() for dep in self._dependencies]
        if not self._has_cached or self._cached_deps != current_deps:
            self._cached_value = self._supplier()
            self._cached_deps = current_deps
            self._has_cached = True
        return self._cached_value

    def __call__(self) -> T:
        return self.get()
