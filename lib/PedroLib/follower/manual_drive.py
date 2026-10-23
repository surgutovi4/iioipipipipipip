from __future__ import annotations
import math
from typing import Union, TYPE_CHECKING
from ..drivetrain.drive_powers import DrivePowers
from ..math.vector2d import Vector2D
from ..utils.angle import Angle
from ..utils.helpers import clamp

if TYPE_CHECKING:
    from .follower import Follower
    from ..controllers.controller import Controller
    from ..controllers.pid import PIDController


class ManualDrive:
    """
    Утилиты ручного телеуправления: fieldCentric вождение,
    headingLock с предиктивным торможением и driveOrHold.
    Полная эквивалентность com.pedropathing.follower.ManualDrive.
    """

    AUTO_HOLD_INPUT_THRESHOLD: float = 0.1
    AUTO_HOLD_VELOCITY_THRESHOLD: float = 0.2

    @staticmethod
    def field_centric(
        powers_or_fwd: Union[DrivePowers, float],
        current_heading_or_strafe: float = 0.0,
        offset_heading_or_turn: float = 0.0,
        current_heading: float = 0.0,
        offset_heading: float = 0.0,
    ) -> DrivePowers:
        if isinstance(powers_or_fwd, DrivePowers):
            powers = powers_or_fwd
            cur_h = current_heading_or_strafe
            off_h = offset_heading_or_turn
            field_rel = Vector2D.cartesian(powers.forward, powers.strafe).rotate(-(cur_h + off_h))
            return DrivePowers(field_rel.x, field_rel.y, powers.turn)
        else:
            powers = DrivePowers(float(powers_or_fwd), float(current_heading_or_strafe), float(offset_heading_or_turn))
            field_rel = Vector2D.cartesian(powers.forward, powers.strafe).rotate(-(current_heading + offset_heading))
            return DrivePowers(field_rel.x, field_rel.y, powers.turn)

    @staticmethod
    def heading_lock(
        follower: 'Follower',
        heading_controller: Union['Controller', 'PIDController'],
        powers: DrivePowers,
        target_heading: float,
        heading_linear: float = 0.0,
        heading_quadratic: float = 0.0,
        strength: float = 0.5,
    ) -> DrivePowers:
        if heading_linear == 0.0 and heading_quadratic == 0.0:
            heading_error = Angle.normalize_signed(target_heading - follower.pose().heading)
            power = heading_controller.calculate(target_heading, heading_error, follower.twist().omega)
            return DrivePowers(powers.forward, powers.strafe, power)

        # Predictive braking heading lock
        angular_vel = follower.velocity().omega
        brake_dist = (
            heading_linear * angular_vel
            + heading_quadratic * angular_vel * angular_vel * (1.0 if angular_vel >= 0 else -1.0)
        )
        heading_error = Angle.normalize_signed(target_heading - follower.pose().heading)
        error = heading_error - brake_dist
        raw_power = clamp(heading_controller.calculate(0.0, error), -0.3, 1.0) * strength
        return DrivePowers(powers.forward, powers.strafe, raw_power)

    @staticmethod
    def drive_or_hold(
        follower: 'Follower',
        powers_or_fwd: Union[DrivePowers, float],
        input_threshold_or_strafe: float = AUTO_HOLD_INPUT_THRESHOLD,
        velocity_threshold_or_turn: float = AUTO_HOLD_VELOCITY_THRESHOLD,
        input_threshold: float = AUTO_HOLD_INPUT_THRESHOLD,
        velocity_threshold: float = AUTO_HOLD_VELOCITY_THRESHOLD,
    ) -> None:
        if isinstance(powers_or_fwd, DrivePowers):
            powers = powers_or_fwd
            in_thresh = input_threshold_or_strafe
            vel_thresh = velocity_threshold_or_turn
        else:
            powers = DrivePowers(float(powers_or_fwd), float(input_threshold_or_strafe), float(velocity_threshold_or_turn))
            in_thresh = input_threshold
            vel_thresh = velocity_threshold

        input_active = ManualDrive._has_input(powers, in_thresh)

        if (follower.manual() or follower.idle()) and not input_active and follower.velocity().to_vector2d().magnitude() < vel_thresh:
            follower.hold(follower.pose())
        elif input_active or follower.manual():
            follower.manual(powers)

    @staticmethod
    def _has_input(powers: Optional[DrivePowers], threshold: float) -> bool:
        if powers is None:
            return False
        return (
            abs(powers.forward) > threshold
            or abs(powers.strafe) > threshold
            or abs(powers.turn) > threshold
        )

    # CamelCase aliases
    fieldCentric = field_centric
    headingLock = heading_lock
    driveOrHold = drive_or_hold
