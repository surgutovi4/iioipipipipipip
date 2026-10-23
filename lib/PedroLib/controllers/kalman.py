from __future__ import annotations
from typing import List


class KalmanFilter:
    """
    1D-фильтр Калмана (com.pedropathing.controllers.filters.KalmanFilter).
    """

    def __init__(
        self,
        model_covariance: float,
        data_covariance: float,
        start_state: float = 0.0,
        start_variance: float = 1.0,
        start_gain: float = 1.0,
    ):
        self.model_covariance = float(model_covariance)
        self.data_covariance = float(data_covariance)
        self.reset(start_state, start_variance, start_gain)

    def reset(self, start_state: float = 0.0, start_variance: float = 1.0, start_gain: float = 1.0) -> None:
        self._state = float(start_state)
        self._variance = float(start_variance)
        self._kalman_gain = float(start_gain)

    def update(self, update_data_or_measurement: float, update_projection: float | None = None) -> float:
        """
        Обновление фильтра:
        - update(measurement): updateData = 0, updateProjection = measurement
        - update(update_data, update_projection): updateData = update_data, updateProjection = update_projection
        """
        if update_projection is None:
            update_data = 0.0
            proj = float(update_data_or_measurement)
        else:
            update_data = float(update_data_or_measurement)
            proj = float(update_projection)

        self._state += update_data
        self._variance += self.model_covariance
        self._kalman_gain = self._variance / (self._variance + self.data_covariance)
        self._state += self._kalman_gain * (proj - self._state)
        self._variance *= (1.0 - self._kalman_gain)
        return self._state

    def state(self) -> float:
        return self._state

    @property
    def current_state(self) -> float:
        return self._state

    @property
    def variance(self) -> float:
        return self._variance

    @property
    def kalman_gain(self) -> float:
        return self._kalman_gain

    def output(self) -> List[str]:
        return [
            f"State: {self._state}",
            f"Variance: {self._variance}",
            f"Kalman Gain: {self._kalman_gain}",
        ]

    def get_state(self) -> float:
        return self._state
