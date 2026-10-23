from __future__ import annotations
import time
import math
from enum import Enum
from typing import Optional, Any, Callable, Union

from .localizer import Localizer
from .motion_state import MotionState
from ..config.config_var import ConfigVar
from ..math.pose import Pose
from ..math.velocity import Velocity
from ..math.twist import Twist
from ..utils.angle import Angle
from ..controllers.kalman import KalmanFilter


class ResetMode(Enum):
    RECALIBRATE_IMU = "RECALIBRATE_IMU"
    RESET_AND_RECALIBRATE_IMU = "RESET_AND_RECALIBRATE_IMU"
    NONE = "NONE"


class PinpointConfig:
    """
    Configuration for the GoBilda / FTC Pinpoint Localizer.
    Matches PedroPathing PinpointConfig exactly.
    """

    def __init__(
        self,
        config_fn: Optional[Callable[[PinpointConfig], None]] = None,
        name: str = "pinpoint",
        x_pod_offset: float = 0.0,
        y_pod_offset: float = 0.0,
        offset_units: str = "INCH",
        global_distance_unit: str = "INCH",
        encoder_resolution_unit: str = "INCH",
        pod_type: str = "goBILDA_4_BAR_POD",
        ticks_per_unit: Optional[float] = None,
        x_pod_direction: int = 1,
        y_pod_direction: int = 1,
        reset_mode: ResetMode = ResetMode.RECALIBRATE_IMU,
        **kwargs: Any,
    ) -> None:
        self.name: ConfigVar[str] = ConfigVar(name)
        self.x_pod_offset: ConfigVar[float] = ConfigVar(x_pod_offset)
        self.y_pod_offset: ConfigVar[float] = ConfigVar(y_pod_offset)
        self.offset_units: ConfigVar[str] = ConfigVar(offset_units)
        self.global_distance_unit: ConfigVar[str] = ConfigVar(global_distance_unit)
        self.encoder_resolution_unit: ConfigVar[str] = ConfigVar(encoder_resolution_unit)
        self.pod_type: ConfigVar[str] = ConfigVar(pod_type)
        self.ticks_per_unit: ConfigVar[Optional[float]] = ConfigVar(ticks_per_unit)
        self.x_pod_direction: ConfigVar[int] = ConfigVar(x_pod_direction)
        self.y_pod_direction: ConfigVar[int] = ConfigVar(y_pod_direction)
        self.reset_mode: ConfigVar[ResetMode] = ConfigVar(reset_mode)

        # Aliases for exact Java PedroPathing field names
        self.xPodOffset = self.x_pod_offset
        self.yPodOffset = self.y_pod_offset
        self.offsetUnits = self.offset_units
        self.globalDistanceUnit = self.global_distance_unit
        self.encoderResolutionUnit = self.encoder_resolution_unit
        self.podType = self.pod_type
        self.ticksPerUnit = self.ticks_per_unit
        self.xPodDirection = self.x_pod_direction
        self.yPodDirection = self.y_pod_direction
        self.resetMode = self.reset_mode

        for k, v in kwargs.items():
            if hasattr(self, k):
                attr = getattr(self, k)
                if isinstance(attr, ConfigVar):
                    attr.set(v)

        if config_fn is not None:
            config_fn(self)


class PinpointLocalizer(Localizer):
    """
    Localization provider for the GoBilda Pinpoint Odometry Computer
    as well as USB/Serial ESP32 Pinpoint drivers (lib/pinpoint.py).
    
    Provides 100% parity with PedroPathing's PinpointLocalizer while
    retaining seamless backward compatibility with Eternity robot control.
    """

    ResetMode = ResetMode

    def __init__(
        self,
        hardware_map_or_driver: Any = None,
        config: Optional[PinpointConfig] = None,
        pinpoint_driver: Any = None,
        **kwargs: Any,
    ) -> None:
        if pinpoint_driver is not None and hardware_map_or_driver is None:
            hardware_map_or_driver = pinpoint_driver

        if isinstance(hardware_map_or_driver, PinpointConfig) and config is None:
            config = hardware_map_or_driver
            hardware_map_or_driver = None

        self._config = config if config is not None else PinpointConfig()
        self._global_distance_unit = self._config.global_distance_unit.get()
        self._reset_mode = self._config.reset_mode.get()

        self._pinpoint: Any = None

        # Resolve driver from hardware_map or raw object
        if hardware_map_or_driver is not None:
            if hasattr(hardware_map_or_driver, "get") and callable(hardware_map_or_driver.get):
                try:
                    self._pinpoint = hardware_map_or_driver.get(self._config.name.get())
                except Exception:
                    self._pinpoint = hardware_map_or_driver
            else:
                self._pinpoint = hardware_map_or_driver

        self._pose = Pose.zero()
        self._velocity = Velocity.zero()
        self._twist = Twist.zero()
        self._motion_state = MotionState(self._pose, self._velocity, self._twist)

        self._last_time = time.perf_counter()
        self._last_x = 0.0
        self._last_y = 0.0
        self._last_heading = 0.0

        # Kalman filters for velocity estimation when hardware doesn't supply it
        self._kf_vx = KalmanFilter(model_covariance=0.05, data_covariance=0.2)
        self._kf_vy = KalmanFilter(model_covariance=0.05, data_covariance=0.2)
        self._kf_omega = KalmanFilter(model_covariance=0.02, data_covariance=0.1)

        self._configure_driver()
        self.reset()
        self.update()

    def _configure_driver(self) -> None:
        if self._pinpoint is None:
            return

        # If GoBildaPinpointDriver Java-style interface
        if hasattr(self._pinpoint, "setOffsets"):
            try:
                self._pinpoint.setOffsets(
                    self._config.x_pod_offset.get(),
                    self._config.y_pod_offset.get(),
                    self._config.offset_units.get(),
                )
            except Exception:
                pass

        if hasattr(self._pinpoint, "setEncoderResolution"):
            try:
                tpu = self._config.ticks_per_unit.get()
                if tpu is not None:
                    self._pinpoint.setEncoderResolution(
                        float(tpu), self._config.encoder_resolution_unit.get()
                    )
                else:
                    self._pinpoint.setEncoderResolution(self._config.pod_type.get())
            except Exception:
                pass

        if hasattr(self._pinpoint, "setEncoderDirections"):
            try:
                self._pinpoint.setEncoderDirections(
                    self._config.x_pod_direction.get(),
                    self._config.y_pod_direction.get(),
                )
            except Exception:
                pass

    def set_driver(self, pinpoint_driver: Any) -> None:
        self._pinpoint = pinpoint_driver
        self._configure_driver()
        self.reset()
        self.update()

    def set_pose(self, pose: Pose) -> None:
        self._pose = pose
        self._last_x = pose.x
        self._last_y = pose.y
        self._last_heading = pose.heading
        self._last_time = time.perf_counter()
        self._velocity = Velocity.zero()
        self._twist = Twist.zero()
        self._motion_state = MotionState(self._pose, self._velocity, self._twist)

        if self._pinpoint is not None:
            if hasattr(self._pinpoint, "setPosition"):
                try:
                    self._pinpoint.setPosition(
                        self._global_distance_unit,
                        pose.x,
                        pose.y,
                        "RADIANS",
                        pose.heading,
                    )
                except Exception:
                    pass
            elif hasattr(self._pinpoint, "reset_pose"):
                try:
                    self._pinpoint.reset_pose(x=pose.x, y=pose.y, heading=pose.heading_deg)
                except Exception:
                    pass

    def setPose(self, pose: Pose) -> None:
        self.set_pose(pose)

    def update(self) -> None:
        now = time.perf_counter()
        dt = now - self._last_time

        if self._pinpoint is not None:
            if hasattr(self._pinpoint, "update"):
                try:
                    self._pinpoint.update()
                except Exception:
                    pass

            # 1. Native GoBildaPinpointDriver style getters
            if hasattr(self._pinpoint, "getPosX") and hasattr(self._pinpoint, "getPosY"):
                try:
                    raw_x = float(self._pinpoint.getPosX(self._global_distance_unit))
                    raw_y = float(self._pinpoint.getPosY(self._global_distance_unit))
                    cur_h = float(self._pinpoint.getHeading("RADIANS"))
                    self._pose = Pose(raw_x, raw_y, cur_h)

                    if hasattr(self._pinpoint, "getVelX") and hasattr(self._pinpoint, "getVelY"):
                        vel_x = float(self._pinpoint.getVelX(self._global_distance_unit))
                        vel_y = float(self._pinpoint.getVelY(self._global_distance_unit))
                        omega = float(
                            self._pinpoint.getHeadingVelocity("RADIANS")
                            if hasattr(self._pinpoint, "getHeadingVelocity")
                            else 0.0
                        )
                        self._velocity = Velocity(vel_x, vel_y, omega)
                        self._twist = Twist(vel_x, vel_y, omega)
                        self._motion_state = MotionState(self._pose, self._velocity, self._twist)
                        self._last_time = now
                        self._last_x = raw_x
                        self._last_y = raw_y
                        self._last_heading = cur_h
                        return
                except Exception:
                    pass

            # 2. Eternity lib/pinpoint.py style getters
            if hasattr(self._pinpoint, "get_pose"):
                try:
                    raw_x, raw_y, raw_h_deg = self._pinpoint.get_pose()
                    cur_h = float(raw_h_deg)
                    self._pose = Pose(raw_x, raw_y, cur_h)
                except Exception:
                    cur_h = float(self._pose.heading)
            else:
                cur_h = float(self._pose.heading)
        else:
            cur_h = float(self._pose.heading)

        # Numerical differentiation with Kalman filtering for velocity
        if dt > 1e-4 and dt < 0.5:
            raw_vx = (self._pose.x - self._last_x) / dt
            raw_vy = (self._pose.y - self._last_y) / dt
            dh = Angle.error_deg(self._last_heading, cur_h)
            raw_omega = dh / dt

            filt_vx = self._kf_vx.update(raw_vx)
            filt_vy = self._kf_vy.update(raw_vy)
            filt_omega = self._kf_omega.update(raw_omega)

            self._velocity = Velocity(filt_vx, filt_vy, filt_omega)
            self._twist = Twist(filt_vx, filt_vy, filt_omega)
        elif dt >= 0.5:
            self._velocity = Velocity.zero()
            self._twist = Twist.zero()

        self._last_time = now
        self._last_x = self._pose.x
        self._last_y = self._pose.y
        self._last_heading = cur_h

        self._motion_state = MotionState(self._pose, self._velocity, self._twist)

    def state(self) -> MotionState:
        return self._motion_state

    def reset(self) -> None:
        if self._pinpoint is not None:
            if self._reset_mode == ResetMode.RESET_AND_RECALIBRATE_IMU:
                if hasattr(self._pinpoint, "resetPosAndIMU"):
                    try:
                        self._pinpoint.resetPosAndIMU()
                    except Exception:
                        pass
            elif self._reset_mode == ResetMode.RECALIBRATE_IMU:
                if hasattr(self._pinpoint, "recalibrateIMU"):
                    try:
                        self._pinpoint.recalibrateIMU()
                    except Exception:
                        pass

            if hasattr(self._pinpoint, "reset_pose"):
                try:
                    self._pinpoint.reset_pose(0.0, 0.0, 0.0)
                except Exception:
                    pass

        self.set_pose(Pose.zero())
        self._kf_vx.reset(0, 1, 1)
        self._kf_vy.reset(0, 1, 1)
        self._kf_omega.reset(0, 1, 1)
