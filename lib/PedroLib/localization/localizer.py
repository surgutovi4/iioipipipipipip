from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, Any
from ..math.pose import Pose
from ..math.velocity import Velocity
from ..math.twist import Twist
from .motion_state import MotionState


class Localizer(ABC):
    """
    Абстрактный интерфейс локализатора робота.
    Полная эквивалентность com.pedropathing.localization.Localizer.
    """

    @abstractmethod
    def set_pose(self, pose: Pose) -> None:
        """Устанавливает текущую позу робота."""
        pass

    def set_x(self, x: float) -> None:
        self.set_pose(self.pose().with_x(x))

    def set_y(self, y: float) -> None:
        self.set_pose(self.pose().with_y(y))

    def set_heading(self, heading: float) -> None:
        self.set_pose(self.pose().with_heading(heading))

    @property
    def pose(self) -> Pose:
        return self.state().pose

    @property
    def twist(self) -> Twist:
        return self.state().twist

    @property
    def velocity(self) -> Velocity:
        return self.state().velocity

    # Aliases
    get_pose = pose
    get_twist = twist
    get_velocity = velocity
    getPose = pose
    getTwist = twist
    getVelocity = velocity

    @abstractmethod
    def state(self) -> MotionState:
        """Возвращает текущее состояние MotionState."""
        pass

    @abstractmethod
    def update(self) -> None:
        """Опрашивает датчики и обновляет текущее состояние движения."""
        pass

    @abstractmethod
    def reset(self) -> None:
        """Сбрасывает координаты одометрии в (0, 0, 0)."""
        pass

    def debug(self) -> Dict[str, Any]:
        return {
            "pose": self.pose(),
            "twist": self.twist(),
            "velocity": self.velocity(),
        }

    # CamelCase aliases
    def setPose(self, pose: Pose) -> None:
        self.set_pose(pose)

    def setX(self, x: float) -> None:
        self.set_x(x)

    def setY(self, y: float) -> None:
        self.set_y(y)

    def setHeading(self, heading: float) -> None:
        self.set_heading(heading)
