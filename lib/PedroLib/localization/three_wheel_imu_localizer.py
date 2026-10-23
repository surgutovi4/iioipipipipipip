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


class ThreeWheelIMUConfig:
    def __init__(self):
        self.forwardTicksToInches: ConfigVar[float] = ConfigVar.of(1.0)
        self.strafeTicksToInches: ConfigVar[float] = ConfigVar.of(1.0)
        self.turnTicksToRadians: ConfigVar[float] = ConfigVar.of(1.0)

        self.leftPodY: ConfigVar[float] = ConfigVar.of(100.0)
        self.rightPodY: ConfigVar[float] = ConfigVar.of(-100.0)
        self.strafePodX: ConfigVar[float] = ConfigVar.of(-50.0)

        self.imu: ConfigVar[CustomIMU] = ConfigVar.of(RevHubIMU())
        self.imuName: ConfigVar[str] = ConfigVar.of("imu")

        self.leftEncoderName: ConfigVar[str] = ConfigVar.of("leftEncoder")
        self.rightEncoderName: ConfigVar[str] = ConfigVar.of("rightEncoder")
        self.strafeEncoderName: ConfigVar[str] = ConfigVar.of("strafeEncoder")

        self.leftEncoderDirection: ConfigVar[float] = ConfigVar.of(Encoder.FORWARD)
        self.rightEncoderDirection: ConfigVar[float] = ConfigVar.of(Encoder.FORWARD)
        self.strafeEncoderDirection: ConfigVar[float] = ConfigVar.of(Encoder.FORWARD)


class ThreeWheelIMULocalizer(Localizer):
    """
    Трехколесная одометрия с гироскопической коррекцией курса (ThreeWheelIMULocalizer.java).
    """

    def __init__(
        self,
        config: ThreeWheelIMUConfig,
        hardware_map: Any = None,
        left_encoder: Optional[Encoder] = None,
        right_encoder: Optional[Encoder] = None,
        strafe_encoder: Optional[Encoder] = None,
        imu: Optional[CustomIMU] = None,
    ):
        self.config = config
        self._forward_ticks_to_inches = config.forwardTicksToInches.get()
        self._strafe_ticks_to_inches = config.strafeTicksToInches.get()
        self._turn_ticks_to_radians = config.turnTicksToRadians.get()

        self._left_pod_y = config.leftPodY.get()
        self._right_pod_y = config.rightPodY.get()
        self._strafe_pod_x = config.strafePodX.get()

        if imu is not None:
            self._imu = imu
        else:
            self._imu = config.imu.get()
            if hardware_map is not None:
                self._imu.initialize(hardware_map, config.imuName.get())

        if left_encoder is not None and right_encoder is not None and strafe_encoder is not None:
            self._left_encoder = left_encoder
            self._right_encoder = right_encoder
            self._strafe_encoder = strafe_encoder
        elif hardware_map is not None:
            self._left_encoder = Encoder(hardware_map.get(config.leftEncoderName.get()))
            self._right_encoder = Encoder(hardware_map.get(config.rightEncoderName.get()))
            self._strafe_encoder = Encoder(hardware_map.get(config.strafeEncoderName.get()))
        else:
            self._left_encoder = Encoder(None)
            self._right_encoder = Encoder(None)
            self._strafe_encoder = Encoder(None)

        self._left_encoder.set_direction(config.leftEncoderDirection.get())
        self._right_encoder.set_direction(config.rightEncoderDirection.get())
        self._strafe_encoder.set_direction(config.strafeEncoderDirection.get())

        self.use_imu = True
        self._previous_nano = time.perf_counter_ns()
        self._previous_imu_orientation = Angle.normalize(self._imu.get_heading())
        self._pose = Pose.zero()
        self._total_heading = 0.0
        self._motion_state = MotionState.of_velocity(self._pose, Velocity.zero())

    def set_pose(self, set_pose: Pose) -> None:
        self._pose = set_pose
        self._left_encoder.reset()
        self._right_encoder.reset()
        self._strafe_encoder.reset()
        self._motion_state = self._motion_state.with_pose(set_pose)

    def update(self) -> None:
        now = time.perf_counter_ns()
        delta_time_nano = now - self._previous_nano
        self._previous_nano = now

        self._left_encoder.update()
        self._right_encoder.update()
        self._strafe_encoder.update()

        current_imu_orientation = Angle.normalize(self._imu.get_heading())
        imu_delta_radians = Angle.turn_direction(self._previous_imu_orientation, current_imu_orientation) * Angle.smallest_difference(
            current_imu_orientation, self._previous_imu_orientation
        )
        self._previous_imu_orientation = current_imu_orientation

        delta_left = self._left_encoder.get_delta_position()
        delta_right = self._right_encoder.get_delta_position()
        delta_strafe = self._strafe_encoder.get_delta_position()

        pod_y_diff = self._left_pod_y - self._right_pod_y
        if abs(pod_y_diff) < 1e-9:
            pod_y_diff = 1e-9

        delta_x = self._forward_ticks_to_inches * (delta_right * self._left_pod_y - delta_left * self._right_pod_y) / pod_y_diff
        delta_y = self._strafe_ticks_to_inches * (delta_strafe - self._strafe_pod_x * ((delta_right - delta_left) / pod_y_diff))

        if Angle.smallest_difference(0.0, imu_delta_radians) > 0.00005 and self.use_imu:
            delta_radians = imu_delta_radians
        else:
            delta_radians = self._turn_ticks_to_radians * (delta_right - delta_left) / pod_y_diff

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
        self._total_heading += global_deltas.get(2, 0)

        dt_sec = delta_time_nano / 1e9 if delta_time_nano > 0 else 0.02
        current_velocity = Velocity(
            global_deltas.get(0, 0) / dt_sec,
            global_deltas.get(1, 0) / dt_sec,
            global_deltas.get(2, 0) / dt_sec,
        )
        self._motion_state = MotionState.of_velocity(self._pose, current_velocity)

    def state(self) -> MotionState:
        return self._motion_state

    def get_total_heading(self) -> float:
        return self._total_heading

    getTotalHeading = get_total_heading

    def reset(self) -> None:
        self._imu.reset_yaw()
        self._left_encoder.reset()
        self._right_encoder.reset()
        self._strafe_encoder.reset()
        self._pose = Pose.zero()
        self._previous_imu_orientation = Angle.normalize(self._imu.get_heading())
        self._total_heading = 0.0
