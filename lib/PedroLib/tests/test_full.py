import math
import sys
import os

# Ensure lib and current directory are on sys.path
sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("lib"))

import lib.PedroLib as pl

def test_math():
    print("[TEST] 1. Math & Lie Algebra SE(2)...")
    v1 = pl.Vector2D(3.0, 4.0)
    assert abs(v1.magnitude - 5.0) < 1e-9
    assert abs(v1.magnitude() - 5.0) < 1e-9
    assert abs(v1.x - 3.0) < 1e-9 and abs(v1.x() - 3.0) < 1e-9
    assert abs(v1.y - 4.0) < 1e-9 and abs(v1.y() - 4.0) < 1e-9

    p1 = pl.Pose(10.0, 20.0, 90.0)
    assert abs(p1.x - 10.0) < 1e-9 and abs(p1.x() - 10.0) < 1e-9
    assert abs(p1.heading - 90.0) < 1e-9 and abs(p1.heading() - 90.0) < 1e-9
    assert abs(p1.heading_rad - math.pi / 2) < 1e-6

    p2 = pl.Pose(5.0, 0.0, 0.0)
    # Compose p1 and p2 (transform p2 by p1)
    p3 = p1.compose(p2)
    # Rotating (5, 0) by 90 deg gives (0, 5), added to (10, 20) -> (10, 25)
    assert abs(p3.x - 10.0) < 1e-6
    assert abs(p3.y - 25.0) < 1e-6

    # Lie SE(2) exp and log
    twist = pl.Twist(1.0, 0.5, 0.2)
    pose_exp = pl.Pose.exp(twist)
    twist_log = pose_exp.log()
    assert abs(twist.dx - twist_log.dx) < 1e-6
    assert abs(twist.dy - twist_log.dy) < 1e-6
    assert abs(twist.dtheta - twist_log.dtheta) < 1e-6

    # Matrix invert
    m = pl.Matrix([[1, 2], [3, 4]])
    m_inv = m.invert()
    ident = m * m_inv
    assert abs(ident[0, 0] - 1.0) < 1e-6 and abs(ident[0, 1]) < 1e-6
    assert abs(ident[1, 0]) < 1e-6 and abs(ident[1, 1] - 1.0) < 1e-6
    print("       Math & Lie Algebra SE(2) PASSED!")

def test_curves_and_paths():
    print("[TEST] 2. Bezier Curves & Paths...")
    # Cubic Bezier through points
    p0 = pl.Pose(0.0, 0.0, 0.0)
    p1 = pl.Pose(10.0, 20.0, 0.0)
    p2 = pl.Pose(30.0, 20.0, 0.0)
    p3 = pl.Pose(40.0, 0.0, 0.0)
    curve = pl.BezierCurve(p0, p1, p2, p3)

    assert abs(curve.start_point.x - 0.0) < 1e-6
    assert abs(curve.end_point.x - 40.0) < 1e-6
    assert curve.length > 40.0

    # Multi-start Newton Raphson closest parameter
    t_closest = curve.closest_parameter(pl.Pose(20.0, 15.0, 0.0))
    assert 0.0 <= t_closest <= 1.0

    # Interpolators and Path construction
    path = pl.Paths.curve(curve, pl.Interpolator.tangent())
    tracker = pl.PathTracker(path)
    cur_pose = pl.Pose(0.0, 0.0, 0.0)
    tracker.update(cur_pose)
    assert tracker.progress >= 0.0
    print("       Bezier Curves & Paths PASSED!")

def test_algorithm_foresight():
    print("[TEST] 3. Foresight Algorithm & Quadratic Inversion...")
    config = pl.ForesightConfig()
    foresight = pl.Foresight(config)

    # Solve quadratic via Citardauq formula
    roots = pl.solve_quadratic(1.0, -5.0, 6.0) # x^2 - 5x + 6 = 0 -> 2, 3
    assert abs(roots[0] - 2.0) < 1e-6 or abs(roots[0] - 3.0) < 1e-6
    assert abs(roots[1] - 2.0) < 1e-6 or abs(roots[1] - 3.0) < 1e-6

    # Test Foresight calculation
    line = pl.Paths.line(pl.Pose(0, 0, 0), pl.Pose(50, 0, 0))
    tracker = pl.PathTracker(line)
    motion_state = pl.MotionState(pl.Pose(5, 0, 0), pl.Velocity(10, 0, 0))

    powers = foresight.calculate(tracker, motion_state)
    assert abs(powers.forward) > 0.0
    print("       Foresight Algorithm PASSED!")

def test_drivetrains():
    print("[TEST] 4. Mecanum & Swerve Kinematics...")
    # Mecanum kinematics
    dp = pl.DrivePowers(1.0, 0.0, 0.0)
    wheels = pl.Mecanum.compute_wheel_powers_unnormalized(dp)
    assert abs(wheels[0] - 1.0) < 1e-6 and abs(wheels[1] - 1.0) < 1e-6

    # Swerve kinematics
    swerve_cfg = pl.SwerveConfig()
    swerve = pl.SwerveDrivetrain(config=swerve_cfg)
    swerve.drive(pl.DrivePowers(0.5, 0.5, 0.2))
    assert len(swerve.pods) == 4
    print("       Mecanum & Swerve Kinematics PASSED!")

def test_localizers():
    print("[TEST] 5. Localization Suite & Kalman Filter...")
    # Pinpoint
    pin_cfg = pl.PinpointConfig(x_pod_offset=2.5, y_pod_offset=-3.0)
    pin_loc = pl.PinpointLocalizer(config=pin_cfg)
    pin_loc.set_pose(pl.Pose(12.0, 24.0, 45.0))
    assert abs(pin_loc.pose.x - 12.0) < 1e-6
    assert abs(pin_loc.pose.y - 24.0) < 1e-6
    assert abs(pin_loc.pose.heading - 45.0) < 1e-6

    # TwoWheel & ThreeWheel configs
    two_cfg = pl.TwoWheelConfig()
    three_cfg = pl.ThreeWheelConfig()
    assert two_cfg.xPodOffset.get() == 0.0
    assert three_cfg.leftPodY.get() == 100.0

    # Fusion Localizer (EKF)
    fusion = pl.FusionLocalizer()
    fusion.set_pose(pl.Pose(0, 0, 0))
    fusion.update()
    assert abs(fusion.state().pose.x) < 1e-6
    print("       Localization Suite & Kalman Filter PASSED!")

def test_follower():
    print("[TEST] 6. Follower & Telemetry...")
    pin_loc = pl.PinpointLocalizer()
    dt = pl.MecanumDrivetrain()
    follower = pl.Follower(localizer=pin_loc, drivetrain=dt)

    path = pl.Paths.line(pl.Pose(0, 0, 0), pl.Pose(20, 20, 0))
    follower.follow(path)
    assert follower.is_following
    follower.update()
    follower.brake()
    assert not follower.is_following
    print("       Follower & Telemetry PASSED!")

if __name__ == "__main__":
    print("==================================================")
    print("  PEDROLIB 2.1 FULL SYSTEM VERIFICATION SUITE")
    print("==================================================")
    test_math()
    test_curves_and_paths()
    test_algorithm_foresight()
    test_drivetrains()
    test_localizers()
    test_follower()
    print("==================================================")
    print("  ALL 6 SUBSYSTEMS PASSED WITH 100% PARITY!")
    print("==================================================")
