from __future__ import annotations
from typing import Optional
from ..math.pose import Pose
from ..math.velocity import Velocity
from ..math.twist import Twist


class MotionState:
    """
    Состояние движения робота в заданный момент времени:
    поза (Pose), глобальная скорость (Velocity) и локальный твист (Twist).
    Полная эквивалентность com.pedropathing.localization.MotionState.
    """

    __slots__ = ("_pose", "_velocity", "_twist")

    def __init__(self, pose: Pose, velocity: Optional[Velocity] = None, twist: Optional[Twist] = None):
        self._pose = pose
        self._velocity = velocity if velocity is not None else Velocity.zero()
        if twist is not None:
            self._twist = twist
        else:
            self._twist = self._velocity.to_twist(self._pose.heading)

    @classmethod
    def zero(cls) -> MotionState:
        return cls(Pose.zero(), Velocity.zero(), Twist.zero())

    @classmethod
    def of_velocity(cls, pose: Pose, velocity: Velocity) -> MotionState:
        return cls(pose, velocity, velocity.to_twist(pose.heading))

    @classmethod
    def of_twist(cls, pose: Pose, twist: Twist) -> MotionState:
        return cls(pose, twist.to_velocity(pose.heading), twist)

    def with_pose(self, pose: Pose) -> MotionState:
        return MotionState(pose, self._velocity, self._velocity.to_twist(pose.heading))

    @property
    def pose(self) -> Pose:
        return self._pose

    @property
    def velocity(self) -> Velocity:
        return self._velocity

    @property
    def twist(self) -> Twist:
        return self._twist

    # Aliases
    pose_prop = pose
    velocity_prop = velocity
    twist_prop = twist

    # CamelCase aliases
    ofVelocity = of_velocity
    ofTwist = of_twist
    withPose = with_pose

    def __repr__(self) -> str:
        return f"MotionState(pose={self._pose}, velocity={self._velocity}, twist={self._twist})"
