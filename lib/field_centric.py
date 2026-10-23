import math
from typing import Union, Callable
from mecanum_drive import MecanumDrive


class FieldCentricDrive:
    def __init__(self, mecanum: MecanumDrive, heading_source: Union[object, Callable[[], float]], invert_gyro: bool = False):
        self.mecanum = mecanum
        self.heading_source = heading_source
        self.heading_offset = 0.0
        self.invert_gyro = invert_gyro

    def get_current_heading(self) -> float:
        raw_heading = 0.0
        if callable(self.heading_source):
            raw_heading = float(self.heading_source())
        elif hasattr(self.heading_source, 'get_heading'):
            raw_heading = float(self.heading_source.get_heading())
        elif hasattr(self.heading_source, 'heading'):
            raw_heading = float(self.heading_source.heading)

        val = raw_heading - self.heading_offset
        return -val if self.invert_gyro else val

    def reset_heading(self, new_angle_deg: float = 0.0) -> None:
        raw_heading = 0.0
        if callable(self.heading_source):
            raw_heading = float(self.heading_source())
        elif hasattr(self.heading_source, 'get_heading'):
            raw_heading = float(self.heading_source.get_heading())
        elif hasattr(self.heading_source, 'heading'):
            raw_heading = float(self.heading_source.heading)

        self.heading_offset = raw_heading - new_angle_deg
        print(f"[FieldCentric] Угол сброшен на {new_angle_deg}° (offset={self.heading_offset:.2f}°)")

    def drive(self, x_field: float, y_field: float, turn: float, speed_scale: float = 1.0) -> None:
        heading_deg = self.get_current_heading()
        heading_rad = math.radians(heading_deg)

        cos_h = math.cos(-heading_rad)
        sin_h = math.sin(-heading_rad)

        x_robot = x_field * cos_h - y_field * sin_h
        y_robot = x_field * sin_h + y_field * cos_h

        self.mecanum.drive(x=x_robot, y=y_robot, turn=turn, speed_scale=speed_scale)

    def stop(self) -> None:
        self.mecanum.stop()
