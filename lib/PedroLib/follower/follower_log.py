from __future__ import annotations
from typing import Dict, Any


class FollowerLog:
    """
    Структурированный лог состояния следования по пути, локализации, привода и алгоритма.
    Полная эквивалентность com.pedropathing.follower.FollowerLog.
    """

    def __init__(
        self,
        follow_state: Dict[str, Any],
        localizer: Dict[str, Any],
        drivetrain: Dict[str, Any],
        algorithm: Dict[str, Any],
    ):
        self.follow_state = follow_state
        self.localizer = localizer
        self.drivetrain = drivetrain
        self.algorithm = algorithm

        # CamelCase aliases
        self.followState = follow_state

    @classmethod
    def of(
        cls,
        follow_state: Dict[str, Any],
        localizer: Dict[str, Any],
        drivetrain: Dict[str, Any],
        algorithm: Dict[str, Any],
    ) -> FollowerLog:
        return cls(follow_state, localizer, drivetrain, algorithm)

    def __repr__(self) -> str:
        lines = [
            f"Follower {self.follow_state},",
            f"Localizer {self.localizer},",
            f"Algorithm {self.algorithm},",
            f"Drivetrain {self.drivetrain}",
        ]
        return "\n".join(lines)
