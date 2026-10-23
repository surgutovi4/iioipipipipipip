from __future__ import annotations
import math
from typing import Any, Optional
from .localizer import Localizer
from .motion_state import MotionState
from ..config.config_var import ConfigVar
from ..math.pose import Pose
from ..math.velocity import Velocity


class OTOSConfig:
    """
    Конфигурация датчика SparkFun OTOS (Optical Tracking Odometry Sensor).
    """

    def __init__(self):
        self.name: ConfigVar[str] = ConfigVar.of("otos")
        self.offset: ConfigVar[Pose] = ConfigVar.of(Pose.zero())
        self.linearUnit: ConfigVar[str] = ConfigVar.of("INCHES")
        self.linearScalar: ConfigVar[float] = ConfigVar.of(1.0)
        self.angularScalar: ConfigVar[float] = ConfigVar.of(1.0)

        # Aliases
        self.linear_unit = self.linearUnit
        self.linear_scalar = self.linearScalar
        self.angular_scalar = self.angularScalar


class OTOSLocalizer(Localizer):
    """
    Локализатор на базе оптического сенсора SparkFun OTOS (OTOSLocalizer.java).
    """

    def __init__(self, hardware_or_sensor: Any, config: Optional[OTOSConfig] = None):
        self.config = config if config is not None else OTOSConfig()

        if hasattr(hardware_or_sensor, "get"):
            self._otos = hardware_or_sensor.get(self.config.name.get())
        else:
            self._otos = hardware_or_sensor

        if self._otos is not None:
            if hasattr(self._otos, "setLinearUnit"):
                self._otos.setLinearUnit(self.config.linearUnit.get())
            if hasattr(self._otos, "setAngularUnit"):
                self._otos.setAngularUnit("RADIANS")

            offset = self.config.offset.get()
            if hasattr(self._otos, "setOffset"):
                self._otos.setOffset(offset.x, offset.y, offset.heading + math.pi * 0.5)

            if hasattr(self._otos, "setLinearScalar"):
                self._otos.setLinearScalar(self.config.linearScalar.get())
            if hasattr(self._otos, "setAngularScalar"):
                self._otos.setAngularScalar(self.config.angularScalar.get())

            if hasattr(self._otos, "calibrateImu"):
                self._otos.calibrateImu()
            if hasattr(self._otos, "resetTracking"):
                self._otos.resetTracking()

        self._pose = Pose.zero()
        self._motion_state = MotionState.of_velocity(self._pose, Velocity.zero())
        self.update()

    def set_pose(self, pose: Pose) -> None:
        self._pose = pose
        if self._otos is not None and hasattr(self._otos, "setPosition"):
            self._otos.setPosition(pose.x, pose.y, pose.heading + math.pi * 0.5)
        self._motion_state = self._motion_state.with_pose(pose)

    def update(self) -> None:
        if self._otos is None:
            return

        pos = getattr(self._otos, "getPosition", lambda: None)()
        vel = getattr(self._otos, "getVelocity", lambda: None)()

        if pos is not None and vel is not None:
            px = getattr(pos, "x", 0.0)
            py = getattr(pos, "y", 0.0)
            ph = getattr(pos, "h", 0.0) - math.pi * 0.5

            vx = getattr(vel, "x", 0.0)
            vy = getattr(vel, "y", 0.0)
            vh = getattr(vel, "h", 0.0)

            self._pose = Pose(px, py, ph)
            current_velocity = Velocity(vx, vy, vh)
            self._motion_state = MotionState.of_velocity(self._pose, current_velocity)

    def state(self) -> MotionState:
        return self._motion_state

    def reset(self) -> None:
        if self._otos is not None and hasattr(self._otos, "resetTracking"):
            self._otos.resetTracking()
        self._pose = Pose.zero()
        self._motion_state = MotionState.of_velocity(self._pose, Velocity.zero())
