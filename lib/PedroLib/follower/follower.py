from __future__ import annotations
import time
from enum import Enum
from typing import Callable, List, Optional, Union, Dict, Any, TYPE_CHECKING
from .follower_log import FollowerLog
from ..algorithm.algorithm import Algorithm
from ..algorithm.foresight import Foresight
from ..algorithm.foresight_config import ForesightConfig
from ..config.config_var import ConfigVar
from ..drivetrain.drive_powers import DrivePowers
from ..drivetrain.drivetrain import Drivetrain
from ..localization.localizer import Localizer
from ..math.pose import Pose
from ..math.twist import Twist
from ..math.velocity import Velocity
from ..math.vector2d import Vector2D
from ..paths.path import Path
from ..paths.path_segment import PathSegment
from ..paths.path_tracker import PathTracker
from ..curves.curve import Curve


class CallableBool:
    __slots__ = ("_val",)

    def __init__(self, val: bool):
        self._val = bool(val)

    def __bool__(self) -> bool:
        return self._val

    def __call__(self) -> bool:
        return self._val

    def __repr__(self) -> str:
        return repr(self._val)

    def __eq__(self, other: Any) -> bool:
        return self._val == bool(other)


class Mode(Enum):
    FOLLOW = "FOLLOW"
    HOLD = "HOLD"
    MANUAL = "MANUAL"
    IDLE = "IDLE"


class Follower:
    """
    Главный координатор траекторного движения PedroLib.
    Полная эквивалентность com.pedropathing.follower.Follower.
    """

    Mode = Mode

    def __init__(
        self,
        localizer: Localizer,
        drivetrain: Drivetrain,
        algorithm: Optional[Algorithm] = None,
        config: Optional[ForesightConfig] = None,
    ):
        self.localizer = localizer
        self.drivetrain = drivetrain
        self.config = config if config is not None else ForesightConfig()
        self.algorithm = algorithm if algorithm is not None else Foresight(self.config)

        self.holdEnd: ConfigVar[bool] = ConfigVar.of(True)
        self.hold_end = self.holdEnd  # snake_case alias

        self._path_tracker: Optional[PathTracker] = None
        self._hold_pose: Optional[Pose] = None
        self._manual_powers: Optional[DrivePowers] = None
        self._mode: Mode = Mode.IDLE
        self._previous_nano_time: int = 0
        self._use_hold_scaling: bool = False
        self._loggers: List[Callable[[FollowerLog], None]] = []
        self._debug: Optional[FollowerLog] = None

    def with_logger(self, logger: Callable[[FollowerLog], None]) -> Follower:
        self._loggers.append(logger)
        return self

    withLogger = with_logger

    def mode(self) -> Mode:
        return self._mode

    def update(self, delta_time: Optional[float] = None) -> None:
        if delta_time is None:
            nano_time = time.perf_counter_ns()
            dt = 0.0
            if self._previous_nano_time != 0:
                dt = (nano_time - self._previous_nano_time) / 1e9
            self._previous_nano_time = nano_time
        else:
            dt = delta_time

        self._debug = None
        self.localizer.update()

        if self._mode == Mode.FOLLOW:
            if self._path_tracker is None or self._path_tracker.done():
                if self.holdEnd.get() and self._path_tracker is not None:
                    self.hold(self._path_tracker.end_pose())
                else:
                    self.stop()
                self._path_tracker = None
            else:
                powers = self.algorithm.calculate_path(
                    self.drivetrain, self._path_tracker, self.localizer.state(), dt
                )
                self.drivetrain.drive(powers, False)

        elif self._mode == Mode.HOLD:
            if self._hold_pose is not None:
                powers = self.algorithm.calculate_hold(
                    self.drivetrain, self._hold_pose, self.localizer.state(), self._use_hold_scaling, dt
                )
                self.drivetrain.drive(powers, False)

        elif self._mode == Mode.MANUAL:
            if self._manual_powers is not None:
                self.drivetrain.drive(self._manual_powers, True)

        elif self._mode == Mode.IDLE:
            self.drivetrain.stop()

        if self._debug is not None and len(self._loggers) > 0:
            self.create_debug()

        for logger in self._loggers:
            logger(self.debug())

    def debug(self) -> FollowerLog:
        if self._debug is None:
            self.create_debug()
        return self._debug  # type: ignore

    def create_debug(self) -> None:
        follow_state: Dict[str, Any] = {
            "mode": self._mode.name,
        }
        if self._mode in (Mode.FOLLOW, Mode.HOLD):
            follow_state["isBusy"] = self.is_busy()
            follow_state["atParametricEnd"] = self.at_parametric_end()
            follow_state["pathIndex"] = self.path_index()

        loc_debug = getattr(self.localizer, "debug", lambda: {})()
        dt_debug = getattr(self.drivetrain, "debug", lambda: {})()
        alg_debug = self.algorithm.debug()

        self._debug = FollowerLog.of(follow_state, loc_debug, dt_debug, alg_debug)

    def _clear_state(self) -> None:
        if self._path_tracker is not None:
            self._path_tracker.release()
        self._path_tracker = None
        self._hold_pose = None
        self._manual_powers = None
        self._use_hold_scaling = True

    def follow(self, path: Path) -> None:
        self._clear_state()
        self._mode = Mode.FOLLOW
        self._path_tracker = PathTracker(path)
        self.algorithm.reset()

    def hold(self, pose: Pose, use_scaling: bool = False) -> None:
        self._clear_state()
        self._mode = Mode.HOLD
        self._hold_pose = pose
        self._use_hold_scaling = use_scaling

    def manual(self, powers_or_fwd: Union[DrivePowers, float], strafe: float = 0.0, turn: float = 0.0) -> None:
        self._clear_state()
        self._mode = Mode.MANUAL
        if isinstance(powers_or_fwd, DrivePowers):
            self._manual_powers = powers_or_fwd
        else:
            self._manual_powers = DrivePowers(float(powers_or_fwd), float(strafe), float(turn))

    def stop(self) -> None:
        self._clear_state()
        self._mode = Mode.IDLE
        self.drivetrain.stop()

    def set_pose(self, pose: Pose) -> None:
        self.localizer.set_pose(pose)

    def set_x(self, x: float) -> None:
        self.localizer.set_x(x)

    def set_y(self, y: float) -> None:
        self.localizer.set_y(y)

    def set_heading(self, heading: float) -> None:
        self.localizer.set_heading(heading)

    setPose = set_pose
    setX = set_x
    setY = set_y
    setHeading = set_heading

    def pose(self) -> Pose:
        return self.localizer.pose()

    def velocity(self) -> Velocity:
        return self.localizer.velocity()

    def twist(self) -> Twist:
        return self.localizer.twist()

    def distance_to_endpoint(self) -> float:
        if self._path_tracker is None:
            return 0.0
        cur_p = self.current_path()
        if cur_p is None:
            return 0.0
        return cur_p.end_pose().distance(self.pose())

    distanceToEndpoint = distance_to_endpoint

    @property
    def following(self) -> CallableBool:
        return CallableBool(self._mode == Mode.FOLLOW)

    is_following = following
    isFollowing = following

    @property
    def is_busy(self) -> CallableBool:
        val = self._mode != Mode.IDLE and self._mode != Mode.MANUAL and self.algorithm.is_busy()
        return CallableBool(val)

    isBusy = is_busy

    @property
    def holding(self) -> CallableBool:
        return CallableBool(self._mode == Mode.HOLD)

    is_holding = holding
    isHolding = holding

    @property
    def manual_mode(self) -> CallableBool:
        return CallableBool(self._mode == Mode.MANUAL)

    is_manual = manual_mode
    isManual = manual_mode

    @property
    def idle(self) -> CallableBool:
        return CallableBool(self._mode == Mode.IDLE)

    is_idle = idle
    isIdle = idle

    def brake(self) -> None:
        self.stop()

    def set_algorithm(self, algorithm: Algorithm) -> None:
        self.algorithm = algorithm

    setAlgorithm = set_algorithm

    def at_parametric_end(self) -> bool:
        if self._mode != Mode.FOLLOW:
            return True
        if self._path_tracker is None:
            return True
        if self._path_tracker.remaining_paths() > 1:
            return False
        return self.algorithm.at_parametric_end()

    atParametricEnd = at_parametric_end

    def completion(self) -> float:
        return self.algorithm.completion()

    def closest_tangent(self) -> Vector2D:
        return self.algorithm.closest_tangent()

    closestTangent = closest_tangent

    def closest_normal(self) -> Vector2D:
        return self.algorithm.closest_normal()

    closestNormal = closest_normal

    def curvature(self) -> float:
        return self.algorithm.curvature()

    def closest_pose(self) -> Pose:
        return self.algorithm.closest_pose()

    closestPose = closest_pose

    def parametric_completion(self) -> float:
        return self.algorithm.parametric_completion()

    parametricCompletion = parametric_completion

    def remaining_distance(self) -> float:
        return self.algorithm.remaining_distance()

    remainingDistance = remaining_distance

    def path_index(self) -> int:
        if self._path_tracker is None:
            return -1
        return self._path_tracker.current_index()

    pathIndex = path_index

    def current_segment(self) -> Optional[PathSegment]:
        if self._path_tracker is None:
            return None
        return self._path_tracker.current()

    currentSegment = current_segment

    def current_curve(self) -> Optional[Curve]:
        seg = self.current_segment()
        if seg is None:
            return None
        return seg.curve

    currentCurve = current_curve

    def current_path(self) -> Optional[Path]:
        if self._path_tracker is None:
            return None
        return self._path_tracker.path()

    currentPath = current_path

    def tangential_velocity(self) -> float:
        return self.velocity().to_vector2d().dot(self.closest_tangent())

    tangentialVelocity = tangential_velocity

    def pose_at(self, completion: float) -> Pose:
        if self._path_tracker is None:
            return self.pose() if self._hold_pose is None else self._hold_pose
        curve = self.current_curve()
        seg = self.current_segment()
        if curve is None or seg is None:
            return self.pose()
        return seg.get(curve.parameter(completion))

    poseAt = pose_at

    def tangent_at(self, completion: float) -> Vector2D:
        if self._path_tracker is None:
            return self.closest_tangent()
        curve = self.current_curve()
        if curve is None:
            return self.closest_tangent()
        return curve.tangent(curve.parameter(completion))

    tangentAt = tangent_at

    def normal_at(self, completion: float) -> Vector2D:
        if self._path_tracker is None:
            return self.closest_normal()
        curve = self.current_curve()
        if curve is None:
            return self.closest_normal()
        return curve.left_normal(curve.parameter(completion))

    normalAt = normal_at

    def curvature_at(self, completion: float) -> float:
        if self._path_tracker is None:
            return self.curvature()
        curve = self.current_curve()
        if curve is None:
            return self.curvature()
        return curve.curvature(curve.parameter(completion))

    curvatureAt = curvature_at

    def follow_and_wait(
        self,
        path: Path,
        timeout_sec: float = 10.0,
        loop_interval: float = 0.02,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> bool:
        """
        Синхронный метод: запускает движение по пути и ожидает завершения или таймаута.
        """
        self.follow(path)
        start_time = time.perf_counter()

        while self.is_busy():
            self.update()
            if (time.perf_counter() - start_time) > timeout_sec:
                self.stop()
                return False
            sleep_fn(loop_interval)

        self.update()
        return True

    def hold_and_wait(
        self,
        pose: Pose,
        timeout_sec: float = 3.0,
        loop_interval: float = 0.02,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> bool:
        self.hold(pose, use_scaling=True)
        start_time = time.perf_counter()

        while (time.perf_counter() - start_time) < timeout_sec:
            self.update()
            if not self.is_busy():
                return True
            sleep_fn(loop_interval)

        return False
