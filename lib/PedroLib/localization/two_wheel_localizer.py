from __future__ import annotations
import math
import time
from typing import Any, Optional
from .localizer import Localizer
from .motion_state import MotionState
from .encoder import Encoder
from .imu import CustomIMU, RevHubIMU
from ..config.config_var import ConfigVar
from ..math.matrix import Matrix
from ..math.pose import Pose
from ..math.velocity import Velocity
from ..utils.angle import Angle


class TwoWheelConfig:
    def __init__(self):
        self.forwardTicksToInches: ConfigVar[float] = ConfigVar.of(1.0)
        self.strafeTicksToInches: ConfigVar[float] = ConfigVar.of(1.0)
        self.xPodOffset: ConfigVar[float] = ConfigVar.of(0.0)
        self.yPodOffset: ConfigVar[float] = ConfigVar.of(0.0)

        self.imu: ConfigVar[CustomIMU] = ConfigVar.of(RevHubIMU())
        self.imuName: ConfigVar[str] = ConfigVar.of("imu")
        self.xPodName: ConfigVar[str] = ConfigVar.of("xPod")
        self.yPodName: ConfigVar[str] = ConfigVar.of("yPod")

        self.xPodDirection: ConfigVar[float] = ConfigVar.of(Encoder.FORWARD)
        self.yPodDirection: ConfigVar[float] = ConfigVar.of(Encoder.FORWARD)

        # Aliases
        self.forward_ticks_to_inches = self.forwardTicksToInches
        self.strafe_ticks_to_inches = self.strafeTicksToInches
        self.x_pod_offset = self.xPodOffset
        self.y_pod_offset = self.yPodOffset


class TwoWheelLocalizer(Localizer):
    """
    Двухколесная одометрия с IMU (TwoWheelLocalizer.java).
    """

    def __init__(
        self,
        config: TwoWheelConfig,
        hardware_map: Any = None,
        x_encoder: Optional[Encoder] = None,
        y_encoder: Optional[Encoder] = None,
        imu: Optional[CustomIMU] = None,
    ):
        self.config = config
        self._forward_ticks_to_inches = config.forwardTicksToInches.get()
        self._strafe_ticks_to_inches = config.strafeTicksToInches.get()
        self._x_pod_offset = config.xPodOffset.get()
        self._y_pod_offset = config.yPodOffset.get()

        if imu is not None:
            self._imu = imu
        else:
            self._imu = config.imu.get()
            if hardware_map is not None:
                self._imu.initialize(hardware_map, config.imuName.get())

        if x_encoder is not None and y_encoder is not None:
            self._x_pod_encoder = x_encoder
            self._y_pod_encoder = y_encoder
        elif hardware_map is not None:
            self._x_pod_encoder = Encoder(hardware_map.get(config.xPodName.get()))
            self._y_pod_encoder = Encoder(hardware_map.get(config.yPodName.get()))
        else:
            self._x_pod_encoder = Encoder(None)
            self._y_pod_encoder = Encoder(None)

        self._x_pod_encoder.set_direction(config.xPodDirection.get())
        self._y_pod_encoder.set_direction(config.yPodDirection.get())

        self._previous_nano = time.perf_counter_ns()
        self._previous_imu_orientation = Angle.normalize(self._imu.get_heading())
        self._pose = Pose.zero()
        self._motion_state = MotionState.of_velocity(self._pose, Velocity.zero())

    def set_pose(self, set_pose: Pose) -> None:
        self._pose = set_pose
        self._x_pod_encoder.reset()
        self._y_pod_encoder.reset()
        self._motion_state = self._motion_state.with_pose(set_pose)

    def update(self) -> None:
        now = time.perf_counter_ns()
        delta_time_nano = now - self._previous_nano
        self._previous_nano = now

        self._x_pod_encoder.update()
        self._y_pod_encoder.update()

        current_imu_orientation = Angle.normalize(self._imu.get_heading())
        delta_radians = Angle.turn_direction(self._previous_imu_orientation, current_imu_orientation) * Angle.smallest_difference(
            current_imu_orientation, self._previous_imu_orientation
        )
        self._previous_imu_orientation = current_imu_orientation

        delta_x = self._forward_ticks_to_inches * self._x_pod_encoder.get_delta_position() - self._x_pod_offset * delta_radians
        delta_y = self._strafe_ticks_to_inches * self._y_pod_encoder.get_delta_position() - self._y_pod_offset * delta_radians

        prev_rot = Matrix.rotation_transform(self._pose.heading)

        if abs(delta_radians) < 0.001:
            term = 1.0 - (delta_radians * delta_radians / 6.0)
            half_delta = delta_radians * 0.5
            trans = Matrix([
                [term, -half_delta, 0.0],
                [half_delta, term, 0.0],
                [0.0, 0.0, 1.0],
            ])
        else:
            sin_d = math.sin(delta_radians)
            cos_d = math.cos(delta_radians)
            trans = Matrix([
                [sin_d / delta_radians, (cos_d - 1.0) / delta_radians, 0.0],
                [(1.0 - cos_d) / delta_radians, sin_d / delta_radians, 0.0],
                [0.0, 0.0, 1.0],
            ])

        robot_deltas = Matrix([[delta_x], [delta_y], [delta_radians]])
        global_deltas = prev_rot.times(trans).times(robot_deltas)

        self._pose = self._pose.plus(
            Pose(global_deltas.get(0, 0), global_deltas.get(1, 0), global_deltas.get(2, 0))
        )

        dt_sec = delta_time_nano / 1e9 if delta_time_nano > 0 else 0.02
        current_velocity = Velocity(
            global_deltas.get(0, 0) / dt_sec,
            global_deltas.get(1, 0) / dt_sec,
            global_deltas.get(2, 0) / dt_sec,
        )
        self._motion_state = MotionState.of_velocity(self._pose, current_velocity)

    def state(self) -> MotionState:
        return self._motion_state

    def reset(self) -> None:
        self._imu.reset_yaw()
        self._x_pod_encoder.reset()
        self._y_pod_encoder.reset()
        self._pose = Pose.zero()
        self._previous_imu_orientation = Angle.normalize(self._imu.get_heading())
