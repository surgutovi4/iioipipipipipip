from __future__ import annotations
from typing import TYPE_CHECKING, Optional, Tuple, List
from .t_value import TValue

if TYPE_CHECKING:
    from ..curves.curve import Curve
    from .interpolator import Interpolator


class PiecewiseInterpolator:
    """
    Кусочно-заданный интерполятор ориентации.
    Полная эквивалентность com.pedropathing.paths.interpolator.PiecewiseInterpolator.
    """

    def __init__(self):
        self._interpolators: List[Tuple[float, 'Interpolator']] = []
        self._greatest_t: float = 0.0

    def until(self, t: float, interpolator: 'Interpolator') -> PiecewiseInterpolator:
        t = float(t)
        if t <= self._greatest_t:
            raise ValueError(f"t was {t} but must be greater than {self._greatest_t}, the greatest t already defined.")
        if t > 1.0:
            raise ValueError("t must be less than or equal to 1.0.")
        self._greatest_t = t
        self._interpolators.append((t, interpolator))
        return self

    def interpolate(self, curve: 'Curve', t: float) -> float:
        if self._greatest_t < 1.0:
            raise RuntimeError("piecewise interpolation must be fully defined before interpolating.")
        TValue.check(t)

        completion = curve.path_completion(t)

        # Find ceilingEntry and lowerEntry
        entry_idx = -1
        for i, (bound_t, _) in enumerate(self._interpolators):
            if bound_t >= completion - 1e-9:
                entry_idx = i
                break
        if entry_idx == -1:
            entry_idx = len(self._interpolators) - 1

        bound_t, active_interp = self._interpolators[entry_idx]

        if entry_idx == 0:
            initial_t = 0.0
        else:
            prev_bound = self._interpolators[entry_idx - 1][0]
            initial_t = curve.parameter(prev_bound)

        final_t = curve.parameter(bound_t)

        denom = final_t - initial_t
        if abs(denom) < 1e-9:
            normalized_t = 1.0
        else:
            normalized_t = (t - initial_t) / denom

        return active_interp.interpolate(curve, normalized_t)
