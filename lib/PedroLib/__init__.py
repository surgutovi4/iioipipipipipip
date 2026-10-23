"""
PedroLib — Высокоточная траекторная библиотека автономной навигации для Eternity Control Hub 2.0.
100% архитектурная, математическая и функциональная реализация алгоритмов PedroPathing
(Foresight, Bezier, Pose Exponential / Lie SE(2), Swerve/Mecanum Kinematics, Sensor Fusion Localizers).
"""
from __future__ import annotations

# Конфигурация
from .config import (
    ConfigVar,
    Modifier,
    Validator,
    Memoize,
    Configuration,
)

# Математика и геометрия
from .math import (
    Vector,
    Vector2D,
    Matrix,
    Velocity,
    Twist,
    Pose,
)

# Утилиты
from .utils import (
    Angle,
    AngleUnit,
    Timer,
    TimeUnit,
    BijectiveMap,
    InterpolatableMap,
    Pair,
    Control,
    Utils,
    DebugString,
    clamp,
    signum,
    linspace,
    lerp,
    is_approx_equal,
    solve_quadratic,
)

# Регуляторы
from .controllers import (
    Controller,
    PIDController,
    PiecewiseController,
    KalmanFilter,
)

# Параметрические кривые
from .curves import (
    Curve,
    Line,
    BasisMatrixSupplier,
    PolynomialMatrix,
    BezierCurve,
    CompoundCurve,
)

# Траектории и интерполяция
from .paths import (
    Interpolator,
    PiecewiseInterpolator,
    Path,
    AtomicPath,
    CompoundPath,
    PathSegment,
    PathTracker,
    Paths,
    PoseFactory,
    TValue,
    Piecewise,
    PiecewiseSegment,
)

# Привод и кинематика
from .drivetrain import (
    DrivePowers,
    Drivetrain,
    CachedMotor,
    Mecanum,
    MecanumDrivetrain,
    MecanumConfig,
    Swerve,
    SwerveDrivetrain,
    SwerveConfig,
    SwervePod,
    CoaxialPod,
    CoaxialPodConfig,
    ZeroPowerBehavior,
)

# Одометрия и локализация
from .localization import (
    MotionState,
    Localizer,
    FusionLocalizer,
    Encoder,
    CustomIMU,
    RevHubIMU,
    TwoWheelLocalizer,
    TwoWheelConfig,
    ThreeWheelLocalizer,
    ThreeWheelConfig,
    ThreeWheelIMULocalizer,
    ThreeWheelIMUConfig,
    PinpointLocalizer,
    PinpointConfig,
    ResetMode,
    OTOSLocalizer,
    OTOSConfig,
    OctoQuadLocalizer,
    OctoQuadConfig,
)

# Алгоритм Foresight
from .algorithm import (
    Algorithm,
    ForesightConfig,
    ForesightPowerAllocator,
    Foresight,
)

# Координатор движения (Follower)
from .follower import (
    Follower,
    FollowerMode,
    FollowerLog,
    ManualDrive,
)

# Логгеры
from .loggers import Loggers

__version__ = "2.1.0"

__all__ = [
    # Config
    "ConfigVar",
    "Modifier",
    "Validator",
    "Memoize",
    "Configuration",
    # Math
    "Vector",
    "Vector2D",
    "Matrix",
    "Velocity",
    "Twist",
    "Pose",
    # Utils
    "Angle",
    "AngleUnit",
    "Timer",
    "TimeUnit",
    "BijectiveMap",
    "InterpolatableMap",
    "Pair",
    "Control",
    "Utils",
    "DebugString",
    "clamp",
    "signum",
    "linspace",
    "lerp",
    "is_approx_equal",
    "solve_quadratic",
    # Controllers
    "Controller",
    "PIDController",
    "PiecewiseController",
    "KalmanFilter",
    # Curves
    "Curve",
    "Line",
    "BasisMatrixSupplier",
    "PolynomialMatrix",
    "BezierCurve",
    "CompoundCurve",
    # Paths
    "Interpolator",
    "PiecewiseInterpolator",
    "Path",
    "AtomicPath",
    "CompoundPath",
    "PathSegment",
    "PathTracker",
    "Paths",
    "PoseFactory",
    "TValue",
    "Piecewise",
    "PiecewiseSegment",
    # Drivetrain
    "DrivePowers",
    "Drivetrain",
    "CachedMotor",
    "Mecanum",
    "MecanumDrivetrain",
    "MecanumConfig",
    "Swerve",
    "SwerveDrivetrain",
    "SwerveConfig",
    "SwervePod",
    "CoaxialPod",
    "CoaxialPodConfig",
    "ZeroPowerBehavior",
    # Localization
    "MotionState",
    "Localizer",
    "FusionLocalizer",
    "Encoder",
    "CustomIMU",
    "RevHubIMU",
    "TwoWheelLocalizer",
    "TwoWheelConfig",
    "ThreeWheelLocalizer",
    "ThreeWheelConfig",
    "ThreeWheelIMULocalizer",
    "ThreeWheelIMUConfig",
    "PinpointLocalizer",
    "PinpointConfig",
    "ResetMode",
    "OTOSLocalizer",
    "OTOSConfig",
    "OctoQuadLocalizer",
    "OctoQuadConfig",
    # Algorithm
    "Algorithm",
    "ForesightConfig",
    "ForesightPowerAllocator",
    "Foresight",
    # Follower
    "Follower",
    "FollowerMode",
    "FollowerLog",
    "ManualDrive",
    # Loggers
    "Loggers",
]
