from __future__ import annotations
import bisect
from typing import Dict, List, Optional
from .controller import Controller


class PiecewiseController(Controller):
    """
    Кусочно-заданный регулятор.
    Применяет различные регуляторы в зависимости от величины ошибки:
    например, один PID для больших расстояний, и другой (более точный) вблизи цели.
    """

    def __init__(self, baseline: Controller):
        self._thresholds: List[float] = [0.0]
        self._controllers: Dict[float, Controller] = {0.0: baseline}

    def put(self, threshold: float, controller: Controller) -> PiecewiseController:
        th = abs(float(threshold))
        if th not in self._controllers:
            bisect.insort(self._thresholds, th)
        self._controllers[th] = controller
        return self

    def _get_controller_for(self, abs_error: float) -> Controller:
        idx = bisect.bisect_right(self._thresholds, abs_error) - 1
        idx = max(0, idx)
        return self._controllers[self._thresholds[idx]]

    def calculate(self, target: float, error: float, derivative: Optional[float] = None) -> float:
        ctrl = self._get_controller_for(abs(error))
        return ctrl.calculate(target, error, derivative)

    def reset(self) -> None:
        for c in self._controllers.values():
            c.reset()
