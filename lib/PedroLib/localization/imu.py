from __future__ import annotations
import math
from abc import ABC, abstractmethod
from typing import Any, Optional


class CustomIMU(ABC):
    """
    Интерфейс для кастомных IMU (CustomIMU.java).
    """

    @abstractmethod
    def initialize(self, hardware_map: Any, name: str) -> None:
        pass

    @abstractmethod
    def get_heading(self) -> float:
        """Возвращает курс робота в радианах."""
        pass

    @abstractmethod
    def reset_yaw(self) -> None:
        pass

    # CamelCase aliases
    def getHeading(self) -> float:
        return self.get_heading()

    def resetYaw(self) -> None:
        self.reset_yaw()


class RevHubIMU(CustomIMU):
    """
    Стандартная имплементация IMU Control Hub (RevHubIMU.java).
    """

    def __init__(self, raw_imu: Any = None):
        self._imu = raw_imu
        self._heading_offset: float = 0.0

    def initialize(self, hardware_map: Any, name: str) -> None:
        if hardware_map is not None and hasattr(hardware_map, "get"):
            self._imu = hardware_map.get(name)

    def get_heading(self) -> float:
        if self._imu is None:
            return 0.0
        if hasattr(self._imu, "getRobotYawPitchRollAngles"):
            angles = self._imu.getRobotYawPitchRollAngles()
            yaw = getattr(angles, "getYaw", lambda unit: 0.0)("RADIANS")
            return yaw - self._heading_offset
        elif hasattr(self._imu, "get_heading"):
            return self._imu.get_heading() - self._heading_offset
        elif hasattr(self._imu, "heading"):
            return float(self._imu.heading) - self._heading_offset
        return 0.0

    def reset_yaw(self) -> None:
        if self._imu is not None and hasattr(self._imu, "resetYaw"):
            self._imu.resetYaw()
        self._heading_offset = 0.0
