from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, Any, TYPE_CHECKING
from ..math.pose import Pose
from ..math.vector2d import Vector2D

if TYPE_CHECKING:
    from ..drivetrain.drive_powers import DrivePowers
    from ..drivetrain.drivetrain import Drivetrain
    from ..paths.path_tracker import PathTracker
    from ..localization.motion_state import MotionState


class Algorithm(ABC):
    """
    Интерфейс алгоритма следования по пути.
    Полная эквивалентность com.pedropathing.algorithm.Algorithm.
    """

    @abstractmethod
    def calculate_path(
        self,
        drivetrain: 'Drivetrain',
        path_tracker: 'PathTracker',
        state: 'MotionState',
        delta_time: float,
    ) -> 'DrivePowers':
        pass

    @abstractmethod
    def calculate_hold(
        self,
        drivetrain: 'Drivetrain',
        target: Pose,
        state: 'MotionState',
        use_scaling: bool,
        delta_time: float,
    ) -> 'DrivePowers':
        pass

    @abstractmethod
    def completion(self) -> float:
        pass

    @abstractmethod
    def closest_pose(self) -> Pose:
        pass

    @abstractmethod
    def closest_tangent(self) -> Vector2D:
        pass

    @abstractmethod
    def closest_normal(self) -> Vector2D:
        pass

    @abstractmethod
    def curvature(self) -> float:
        pass

    @abstractmethod
    def remaining_distance(self) -> float:
        pass

    def parametric_completion(self) -> float:
        return self.completion()

    @abstractmethod
    def at_parametric_end(self) -> bool:
        pass

    @abstractmethod
    def reset(self) -> None:
        pass

    @abstractmethod
    def is_busy(self) -> bool:
        pass

    @abstractmethod
    def debug(self) -> Dict[str, Any]:
        pass

    # CamelCase aliases
    def calculatePath(
        self, drivetrain: 'Drivetrain', path_tracker: 'PathTracker', state: 'MotionState', delta_time: float
    ) -> 'DrivePowers':
        return self.calculate_path(drivetrain, path_tracker, state, delta_time)

    def calculateHold(
        self, drivetrain: 'Drivetrain', target: Pose, state: 'MotionState', use_scaling: bool, delta_time: float
    ) -> 'DrivePowers':
        return self.calculate_hold(drivetrain, target, state, use_scaling, delta_time)

    def closestPose(self) -> Pose:
        return self.closest_pose()

    def closestTangent(self) -> Vector2D:
        return self.closest_tangent()

    def closestNormal(self) -> Vector2D:
        return self.closest_normal()

    def remainingDistance(self) -> float:
        return self.remaining_distance()

    def parametricCompletion(self) -> float:
        return self.parametric_completion()

    def atParametricEnd(self) -> bool:
        return self.at_parametric_end()

    def isBusy(self) -> bool:
        return self.is_busy()
