import time
import math
from typing import Optional, Union
from mecanum_drive import MecanumDrive
from tank_drive import TankDrive
from pinpoint import Pinpoint


def _angle_diff_deg(target: float, current: float) -> float:
    diff = (target - current + 180.0) % 360.0 - 180.0
    return diff


def _clamp(val: float, min_val: float, max_val: float) -> float:
    return max(min_val, min(max_val, val))


class Navigator:
    def __init__(
        self,
        chassis: Union[MecanumDrive, TankDrive],
        pinpoint: Pinpoint,
        kp_pos: float = 0.003,
        kp_heading: float = 0.015,
        min_drive_power: float = 0.15,
        min_turn_power: float = 0.12,
    ):
        self.chassis = chassis
        self.pinpoint = pinpoint
        self.kp_pos = kp_pos
        self.kp_heading = kp_heading
        self.min_drive_power = min_drive_power
        self.min_turn_power = min_turn_power

    def move_to(
        self,
        x: float,
        y: float,
        heading: Optional[float] = None,
        max_speed: float = 0.7,
        pos_tolerance_mm: float = 20.0,
        heading_tolerance_deg: float = 2.5,
        timeout_sec: float = 5.0,
        stop_on_arrival: bool = True,
    ) -> bool:
        start_time = time.time()
        print(f"[Navigator] Начало движения к точке: X={x:.1f}, Y={y:.1f}, H={heading}°")

        is_mecanum = isinstance(self.chassis, MecanumDrive)

        while time.time() - start_time < timeout_sec:
            cur_x, cur_y, cur_h = self.pinpoint.get_pose()

            dx = x - cur_x
            dy = y - cur_y
            dist = math.hypot(dx, dy)

            target_h = heading if heading is not None else cur_h
            dh = _angle_diff_deg(target_h, cur_h)

            pos_reached = dist <= pos_tolerance_mm
            heading_reached = abs(dh) <= heading_tolerance_deg if heading is not None else True

            if pos_reached and heading_reached:
                if stop_on_arrival:
                    self.chassis.stop()
                print(f"[Navigator] [OK] Точка достигнута за {time.time() - start_time:.2f} сек. Текущая поза: ({cur_x:.1f}, {cur_y:.1f}, {cur_h:.1f}°)")
                return True

            if is_mecanum:
                pos_power = _clamp(dist * self.kp_pos, 0.0, max_speed)
                if dist > pos_tolerance_mm and pos_power < self.min_drive_power:
                    pos_power = self.min_drive_power

                if dist > 0.001:
                    vx_field = (dx / dist) * pos_power
                    vy_field = (dy / dist) * pos_power
                else:
                    vx_field = 0.0
                    vy_field = 0.0

                turn_power = 0.0
                if heading is not None and abs(dh) > heading_tolerance_deg:
                    turn_power = _clamp(dh * self.kp_heading, -max_speed, max_speed)
                    if abs(turn_power) < self.min_turn_power:
                        turn_power = math.copysign(self.min_turn_power, dh)

                cur_h_rad = math.radians(cur_h)
                cos_h = math.cos(-cur_h_rad)
                sin_h = math.sin(-cur_h_rad)

                vx_robot = vx_field * cos_h - vy_field * sin_h
                vy_robot = vx_field * sin_h + vy_field * cos_h

                self.chassis.drive(x=vx_robot, y=vy_robot, turn=turn_power, speed_scale=1.0)

            else:
                target_bearing = math.degrees(math.atan2(dx, dy))
                bearing_diff = _angle_diff_deg(target_bearing, cur_h)

                if dist > pos_tolerance_mm:
                    if abs(bearing_diff) > 45.0:
                        turn_pwr = math.copysign(max(self.min_turn_power, min(max_speed, abs(bearing_diff) * self.kp_heading)), bearing_diff)
                        self.chassis.arcade_drive(throttle=0.0, turn=turn_pwr)
                    else:
                        fwd_pwr = max(self.min_drive_power, min(max_speed, dist * self.kp_pos))
                        turn_pwr = _clamp(bearing_diff * self.kp_heading, -0.4, 0.4)
                        self.chassis.arcade_drive(throttle=fwd_pwr, turn=turn_pwr)
                else:
                    if heading is not None and abs(dh) > heading_tolerance_deg:
                        turn_pwr = math.copysign(max(self.min_turn_power, min(max_speed, abs(dh) * self.kp_heading)), dh)
                        self.chassis.arcade_drive(throttle=0.0, turn=turn_pwr)
                    else:
                        self.chassis.stop()

            time.sleep(0.02)

        self.chassis.stop()
        cur_x, cur_y, cur_h = self.pinpoint.get_pose()
        print(f"[Navigator] [!] Таймаут ({timeout_sec}с) при движении к точке. Текущая: ({cur_x:.1f}, {cur_y:.1f}, {cur_h:.1f}°)")
        return False

    def turn_to(
        self,
        target_heading_deg: float,
        max_speed: float = 0.6,
        tolerance_deg: float = 2.0,
        timeout_sec: float = 3.0,
    ) -> bool:
        start_time = time.time()
        while time.time() - start_time < timeout_sec:
            _, _, cur_h = self.pinpoint.get_pose()
            dh = _angle_diff_deg(target_heading_deg, cur_h)

            if abs(dh) <= tolerance_deg:
                self.chassis.stop()
                return True

            turn_power = math.copysign(max(self.min_turn_power, min(max_speed, abs(dh) * self.kp_heading)), dh)

            if isinstance(self.chassis, MecanumDrive):
                self.chassis.drive(x=0.0, y=0.0, turn=turn_power)
            else:
                self.chassis.arcade_drive(throttle=0.0, turn=turn_power)

            time.sleep(0.02)

        self.chassis.stop()
        return False
