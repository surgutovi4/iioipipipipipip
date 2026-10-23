from __future__ import annotations
from typing import TypeVar, Generic, Callable, Protocol

T = TypeVar("T")


class Configuration(Protocol[T]):
    """Протокол конфигурации объекта типа T."""

    def __call__(self, config: T) -> None:
        ...
