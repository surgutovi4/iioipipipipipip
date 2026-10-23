from __future__ import annotations
import bisect
import math
from typing import Dict, List, Optional, Tuple


class InterpolatableMap:
    """
    Отображение с отсортированными ключами и поддержкой интерполяции и поиска ближайших элементов.
    """

    def __init__(self):
        self._keys: List[float] = []
        self._map: Dict[float, float] = {}

    def put(self, key: float, val: float) -> None:
        key = float(key)
        val = float(val)
        if key not in self._map:
            bisect.insort(self._keys, key)
        self._map[key] = val

    def get(self, key: float, default: float = float("nan")) -> float:
        return self._map.get(float(key), default)

    def contains_key(self, key: float) -> bool:
        return float(key) in self._map

    def remove(self, key: float) -> None:
        key = float(key)
        if key in self._map:
            del self._map[key]
            self._keys.remove(key)

    def closest_key(self, key: float, threshold: float = float("inf")) -> float:
        if not self._keys:
            return float("nan")
        idx = bisect.bisect_left(self._keys, key)
        candidates = []
        if idx < len(self._keys):
            candidates.append(self._keys[idx])
        if idx > 0:
            candidates.append(self._keys[idx - 1])

        best = float("nan")
        best_diff = threshold
        for c in candidates:
            diff = abs(c - key)
            if diff <= best_diff:
                best_diff = diff
                best = c
        return best

    def interpolate(self, key: float) -> float:
        if not self._keys:
            return float("nan")
        if key <= self._keys[0]:
            return self._map[self._keys[0]]
        if key >= self._keys[-1]:
            return self._map[self._keys[-1]]

        idx = bisect.bisect_right(self._keys, key)
        k_lower = self._keys[idx - 1]
        k_upper = self._keys[idx]

        v_lower = self._map[k_lower]
        v_upper = self._map[k_upper]

        if k_upper == k_lower:
            return v_lower

        ratio = (key - k_lower) / (k_upper - k_lower)
        return v_lower + ratio * (v_upper - v_lower)

    def __len__(self) -> int:
        return len(self._keys)


class BijectiveMap:
    """
    Числовое взаимно-однозначное отображение с поддержкой интерполяции.
    Используется для связывания параметра кривой t [0, 1] и длины дуги (completionMap).
    """

    InterpolatableMap = InterpolatableMap

    def __init__(
        self,
        forward_map: Optional[InterpolatableMap] = None,
        reverse_map: Optional[InterpolatableMap] = None,
    ):
        self._forward = forward_map if forward_map is not None else InterpolatableMap()
        self._reverse = reverse_map if reverse_map is not None else InterpolatableMap()

    def put(self, key: float, val: float) -> None:
        """Добавляет соответствие key <-> val в оба направления."""
        k = float(key)
        v = float(val)
        self._forward.put(k, v)
        self._reverse.put(v, k)

    def get(self, key: float) -> float:
        """Возвращает точное значение или интерполированное, если точного нет."""
        if self._forward.contains_key(key):
            return self._forward.get(key)
        return self.interpolate_key(key)

    def invert(self, val: float) -> float:
        """Возвращает ключ по значению (обратное отображение)."""
        if self._reverse.contains_key(val):
            return self._reverse.get(val)
        return self.interpolate_value(val)

    def interpolate_key(self, key: float) -> float:
        """Линейно интерполирует значение по ключу."""
        return self._forward.interpolate(float(key))

    def interpolate_value(self, val: float) -> float:
        """Линейно интерполирует ключ по значению."""
        return self._reverse.interpolate(float(val))

    def closest_key(self, key: float, threshold: float = float("inf")) -> float:
        return self._forward.closest_key(float(key), threshold)

    def closest_value(self, val: float, threshold: float = float("inf")) -> float:
        return self._reverse.closest_key(float(val), threshold)

    def contains_key(self, key: float) -> bool:
        return self._forward.contains_key(float(key))

    def contains_value(self, val: float) -> bool:
        return self._reverse.contains_key(float(val))

    def remove(self, key: float) -> None:
        val = self._forward.get(key)
        if not math.isnan(val):
            self._forward.remove(key)
            self._reverse.remove(val)

    def clear(self) -> None:
        self._forward = InterpolatableMap()
        self._reverse = InterpolatableMap()

    def __len__(self) -> int:
        return len(self._forward)

    # CamelCase aliases
    interpolateKey = interpolate_key
    interpolateValue = interpolate_value
    closestKey = closest_key
    closestValue = closest_value
    containsKey = contains_key
    containsValue = contains_value
