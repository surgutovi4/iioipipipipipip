from __future__ import annotations
import time
from enum import Enum


class TimeUnit(Enum):
    NANOSECONDS = "NANOSECONDS"
    MICROSECONDS = "MICROSECONDS"
    MILLISECONDS = "MILLISECONDS"
    SECONDS = "SECONDS"


class Timer:
    """
    Высокоточный таймер на основе time.perf_counter_ns() / time.perf_counter().
    Совместим с com.pedropathing.utils.Timer.
    """

    def __init__(self):
        self._start_ns: int = time.perf_counter_ns()
        self._paused_ns: int = 0
        self._is_paused: bool = False

    def reset(self) -> None:
        """Сбрасывает отсчет таймера."""
        self._start_ns = time.perf_counter_ns()
        self._paused_ns = 0
        self._is_paused = False

    def nanoseconds(self) -> int:
        """Возвращает прошедшее время в наносекундах."""
        if self._is_paused:
            return self._paused_ns
        return time.perf_counter_ns() - self._start_ns

    def milliseconds(self) -> float:
        """Возвращает прошедшее время в миллисекундах."""
        return self.nanoseconds() / 1e6

    def seconds(self) -> float:
        """Возвращает прошедшее время в секундах."""
        return self.nanoseconds() / 1e9

    def get(self, unit: TimeUnit | str = TimeUnit.SECONDS) -> float:
        """Возвращает время в указанных единицах (TimeUnit.MILLISECONDS, TimeUnit.SECONDS и т.д.)."""
        unit_str = unit.value if isinstance(unit, TimeUnit) else str(unit).upper()
        ns = self.nanoseconds()
        if unit_str == "NANOSECONDS":
            return float(ns)
        elif unit_str == "MICROSECONDS":
            return ns / 1e3
        elif unit_str == "MILLISECONDS":
            return ns / 1e6
        elif unit_str == "SECONDS":
            return ns / 1e9
        return ns / 1e9

    def get_seconds(self) -> float:
        return self.seconds()

    def get_millis(self) -> float:
        return self.milliseconds()

    def pause(self) -> None:
        """Ставит таймер на паузу."""
        if not self._is_paused:
            self._paused_ns = time.perf_counter_ns() - self._start_ns
            self._is_paused = True

    def resume(self) -> None:
        """Возобновляет работу таймера."""
        if self._is_paused:
            self._start_ns = time.perf_counter_ns() - self._paused_ns
            self._is_paused = False
