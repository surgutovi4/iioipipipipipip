from __future__ import annotations
import math
from typing import Any, Optional
from .localizer import Localizer
from .motion_state import MotionState
from ..config.config_var import ConfigVar
from ..math.pose import Pose
from ..math.velocity import Velocity


class OctoQuadConfig:
    def __init__(self):
        self.name: ConfigVar[str] = ConfigVar.of("octoquad")
        self.xPodPort: ConfigVar[int] = ConfigVar.of(0)
        self.yPodPort: ConfigVar[int] = ConfigVar.of(1)
        self.ticksPerUnit: ConfigVar[float] = ConfigVar.of(1.0)
        self.xPodOffset: ConfigVar[float] = ConfigVar.of(0.0)
        self.yPodOffset: ConfigVar[float] = ConfigVar.of(0.0)
        self.headingScalar: ConfigVar[float] = ConfigVar.of(1.0)
        self.localizerVelocityIntervalMS: ConfigVar[int] = ConfigVar.of(50)


class OctoQuadLocalizer(Localizer):
    """
    Локализатор на базе контроллера Digital Chicken Labs OctoQuad (OctoQuadLocalizer.java).
    """

    def __init__(self, hardware_or_octoquad: Any, config: Optional[OctoQuadConfig] = None):
        self.config = config if config is not None else OctoQuadConfig()
        if hasattr(hardware_or_octoquad, "get"):
            self._octoquad = hardware_or_octoquad.get(self.config.name.get())
        else:
            self._octoquad = hardware_or_octoquad

        self._pose = Pose.zero()
        self._motion_state = MotionState.of_velocity(self._pose, Velocity.zero())
        self.update()

    def set_pose(self, pose: Pose) -> None:
        self._pose = pose
        if self._octoquad is not None and hasattr(self._octoquad, "setLocalizerPose"):
            self._octoquad.setLocalizerPose(int(pose.x), int(pose.y), float(pose.heading))
        self._motion_state = self._motion_state.with_pose(pose)

    def update(self) -> None:
        if self._octoquad is None:
            return

        if hasattr(self._octoquad, "readLocalizerData"):
            data = getattr(self._octoquad, "readLocalizerData")()
            if data is not None:
                px = getattr(data, "posX_mm", 0.0)
                py = getattr(data, "posY_mm", 0.0)
                ph = getattr(data, "heading_rad", 0.0)
                vx = getattr(data, "velX_mmS", 0.0)
                vy = getattr(data, "velY_mmS", 0.0)
                vh = getattr(data, "velHeading_radS", 0.0)

                self._pose = Pose(px, py, ph)
                self._motion_state = MotionState.of_velocity(self._pose, Velocity(vx, vy, vh))

    def state(self) -> MotionState:
        return self._motion_state

    def reset(self) -> None:
        if self._octoquad is not None and hasattr(self._octoquad, "resetLocalizerAndCalibrateIMU"):
            self._octoquad.resetLocalizerAndCalibrateIMU()
        self._pose = Pose.zero()
        self._motion_state = MotionState.of_velocity(self._pose, Velocity.zero())
