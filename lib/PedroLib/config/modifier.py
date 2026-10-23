from __future__ import annotations
from abc import ABC, abstractmethod


class Modifier(ABC):
    """
    Модификатор конфигурации.
    Позволяет временно применять изменения (например, ограничения скорости на конкретном участке траектории)
    и затем восстанавливать предыдущие значения.
    """

    @abstractmethod
    def apply(self) -> None:
        """Применяет модификацию к целевой переменной."""
        pass

    @abstractmethod
    def revert(self) -> None:
        """Откатывает значение переменной назад к исходному."""
        pass

    def __enter__(self) -> Modifier:
        self.apply()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.revert()
