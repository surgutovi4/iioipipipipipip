from __future__ import annotations
import math
from typing import Optional, Callable, Union
from ..config.config_var import ConfigVar
from ..config.validator import Validator
from ..config.configuration import Configuration
from ..controllers.controller import Controller
from ..controllers.pid import PIDController
from ..math.matrix import Matrix
from ..math.vector2d import Vector2D


class Constraint:
    NONE: float = float('inf')


class ForesightConfig:
    """
    Конфигурация параметров алгоритма Foresight (com.pedropathing.algorithm.ForesightConfig).
    Все переменные обернуты в ConfigVar с валидаторами и поддержкой модификаторов .at(value).
    """

    Constraint = Constraint

    def __init__(self, config: Optional[Union[Configuration[ForesightConfig], Callable[[ForesightConfig], None]]] = None):
        # Feedback & Feedforward Controllers (настроены под мм и градусы)
        self.headingFeedback: ConfigVar[Controller] = ConfigVar.of(PIDController(kp=0.032, ki=0.0, kd=0.002), Validator.nonnull())
        self.headingStaticFF: ConfigVar[Controller] = ConfigVar.of(Controller.static_feedforward(0.0), Validator.nonnull())
        self.forwardTranslational: ConfigVar[Controller] = ConfigVar.of(PIDController(kp=0.0035, ki=0.0, kd=0.0003), Validator.nonnull())
        self.strafeTranslational: ConfigVar[Controller] = ConfigVar.of(PIDController(kp=0.0040, ki=0.0, kd=0.0003), Validator.nonnull())
        self.brake: ConfigVar[Controller] = ConfigVar.of(PIDController(kp=0.0015, ki=0.0, kd=0.0001), Validator.nonnull())
        self.coast: ConfigVar[Controller] = ConfigVar.of(PIDController(kp=0.0012, ki=0.0, kd=0.0), Validator.nonnull())

        # Scaling in Hold Mode
        self.holdPointTranslationalScaling: ConfigVar[float] = ConfigVar.of(0.45, Validator.nonnegative())
        self.holdPointHeadingScaling: ConfigVar[float] = ConfigVar.of(0.35, Validator.nonnegative())

        # Power & Limits
        self.maxBrakingPower: ConfigVar[float] = ConfigVar.of(0.2, Validator.positive())
        self.maxAccelerationConstraint: ConfigVar[float] = ConfigVar.of(Constraint.NONE, Validator.positive())
        self.maxVelocityConstraint: ConfigVar[float] = ConfigVar.of(Constraint.NONE, Validator.positive())
        self.maxDecelerationConstraint: ConfigVar[float] = ConfigVar.of(Constraint.NONE, Validator.positive())
        self.maxPathSpeed: ConfigVar[float] = ConfigVar.of(Constraint.NONE, Validator.positive())
        self.maxDecelerationScale: ConfigVar[float] = ConfigVar.of(Constraint.NONE, Validator.positive())

        self.brakeAggression: ConfigVar[float] = ConfigVar.of(1.0, Validator.positive())
        self.coastDownToVelocity: ConfigVar[float] = ConfigVar.of(0.0, Validator.nonnegative())
        self.headingDeviationTolerance: ConfigVar[float] = ConfigVar.of(15.0, Validator.nonnegative())  # градусов
        self.translationalDeviationTolerance: ConfigVar[float] = ConfigVar.of(25.0, Validator.nonnegative())  # мм

        self.brakeAtEnd: ConfigVar[bool] = ConfigVar.of(True)
        self.pathSkip: ConfigVar[bool] = ConfigVar.of(True)
        self.headingDriveRatio: ConfigVar[float] = ConfigVar.of(0.5, Validator.nonnegative())

        # Brake Coefficients
        self.linearBrakeCoefficients: ConfigVar[Matrix] = ConfigVar.of(Matrix([[0.0008, 0.0], [0.0, 0.0010]]))
        self.quadraticBrakeCoefficients: ConfigVar[Matrix] = ConfigVar.of(Matrix([[0.000002, 0.0], [0.0, 0.000003]]))
        self.headingBrakeCoefficients: ConfigVar[Vector2D] = ConfigVar.of(Vector2D(0.03, 0.01))

        self.cosineScale: ConfigVar[bool] = ConfigVar.of(False)

        # Robot Physical Capabilities (в мм/с и мм/с²)
        self.maxAchievableForwardVelocity: ConfigVar[float] = ConfigVar.of(1500.0, Validator.positive())
        self.maxAchievableStrafeVelocity: ConfigVar[float] = ConfigVar.of(1200.0, Validator.positive())
        self.naturalForwardDeceleration: ConfigVar[float] = ConfigVar.of(2500.0, Validator.positive())
        self.naturalStrafeDeceleration: ConfigVar[float] = ConfigVar.of(2000.0, Validator.positive())

        # Correction distances and Constraints
        self.minCorrectionDistance: ConfigVar[float] = ConfigVar.of(1e-3)
        self.parametricTConstraint: ConfigVar[float] = ConfigVar.of(0.025, Validator.positive())
        self.headingConstraint: ConfigVar[float] = ConfigVar.of(1.5, Validator.positive())  # градусов
        self.translationalConstraint: ConfigVar[float] = ConfigVar.of(15.0, Validator.positive())  # мм
        self.velocityConstraint: ConfigVar[float] = ConfigVar.of(25.0, Validator.positive())  # мм/с
        self.timeoutConstraint: ConfigVar[float] = ConfigVar.of(100.0, Validator.nonnegative())

        # Support snake_case property aliases for backward compatibility
        self.heading_feedback = self.headingFeedback
        self.heading_static_ff = self.headingStaticFF
        self.forward_translational = self.forwardTranslational
        self.strafe_translational = self.strafeTranslational
        self.hold_translational_scaling = self.holdPointTranslationalScaling
        self.hold_heading_scaling = self.holdPointHeadingScaling
        self.max_braking_power = self.maxBrakingPower
        self.brake_aggression = self.brakeAggression
        self.brake_at_end = self.brakeAtEnd
        self.path_skip = self.pathSkip
        self.heading_drive_ratio = self.headingDriveRatio
        self.linear_brake_coefficients = self.linearBrakeCoefficients
        self.quadratic_brake_coefficients = self.quadraticBrakeCoefficients
        self.heading_brake_coefficients = self.headingBrakeCoefficients
        self.cosine_scale = self.cosineScale
        self.max_achievable_forward_velocity = self.maxAchievableForwardVelocity
        self.max_achievable_strafe_velocity = self.maxAchievableStrafeVelocity
        self.natural_forward_deceleration = self.naturalForwardDeceleration
        self.natural_strafe_deceleration = self.naturalStrafeDeceleration
        self.min_correction_distance = self.minCorrectionDistance
        self.parametric_t_constraint = self.parametricTConstraint
        self.heading_constraint = self.headingConstraint
        self.translational_constraint = self.translationalConstraint
        self.velocity_constraint = self.velocityConstraint
        self.timeout_constraint = self.timeoutConstraint

        if config is not None:
            if callable(config):
                config(self)
            elif hasattr(config, "configure"):
                config.configure(self)
