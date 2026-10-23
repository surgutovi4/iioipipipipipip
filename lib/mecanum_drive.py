from typing import Optional


class MecanumDrive:
    def __init__(
        self,
        driver,
        fl: Optional[int] = None,
        fr: Optional[int] = None,
        bl: Optional[int] = None,
        br: Optional[int] = None,
        invert_fl: bool = False,
        invert_fr: bool = False,
        invert_bl: bool = False,
        invert_br: bool = False,
    ):
        self.driver = driver
        self.fl = fl
        self.fr = fr
        self.bl = bl
        self.br = br

        self.inv_fl = -1.0 if invert_fl else 1.0
        self.inv_fr = -1.0 if invert_fr else 1.0
        self.inv_bl = -1.0 if invert_bl else 1.0
        self.inv_br = -1.0 if invert_br else 1.0

        self._motors_state = [0.0] * 8

    def configure_motors(
        self,
        fl: int,
        fr: int,
        bl: int,
        br: int,
        invert_fl: bool = False,
        invert_fr: bool = False,
        invert_bl: bool = False,
        invert_br: bool = False,
    ) -> None:
        self.fl = fl
        self.fr = fr
        self.bl = bl
        self.br = br
        self.inv_fl = -1.0 if invert_fl else 1.0
        self.inv_fr = -1.0 if invert_fr else 1.0
        self.inv_bl = -1.0 if invert_bl else 1.0
        self.inv_br = -1.0 if invert_br else 1.0

    def drive(self, x: float, y: float, turn: float, speed_scale: float = 1.0) -> None:
        if any(idx is None for idx in (self.fl, self.fr, self.bl, self.br)):
            print("[MecanumDrive] [!] Ошибка: Моторы не настроены! Вызовите configure_motors(fl, fr, bl, br).")
            return

        fl_pwr = (y + x + turn) * self.inv_fl
        fr_pwr = (y - x - turn) * self.inv_fr
        bl_pwr = (y - x + turn) * self.inv_bl
        br_pwr = (y + x - turn) * self.inv_br

        max_mag = max(abs(fl_pwr), abs(fr_pwr), abs(bl_pwr), abs(br_pwr))
        if max_mag > 1.0:
            fl_pwr /= max_mag
            fr_pwr /= max_mag
            bl_pwr /= max_mag
            br_pwr /= max_mag

        scale = max(0.0, min(1.0, speed_scale))
        fl_pwr *= scale
        fr_pwr *= scale
        bl_pwr *= scale
        br_pwr *= scale

        self._motors_state[self.fl] = fl_pwr
        self._motors_state[self.fr] = fr_pwr
        self._motors_state[self.bl] = bl_pwr
        self._motors_state[self.br] = br_pwr

        self._send_to_driver()

    def forward(self, speed: float = 0.5) -> None:
        self.drive(x=0.0, y=abs(speed), turn=0.0)

    def backward(self, speed: float = 0.5) -> None:
        self.drive(x=0.0, y=-abs(speed), turn=0.0)

    def strafe_right(self, speed: float = 0.5) -> None:
        self.drive(x=abs(speed), y=0.0, turn=0.0)

    def strafe_left(self, speed: float = 0.5) -> None:
        self.drive(x=-abs(speed), y=0.0, turn=0.0)

    def turn_right(self, speed: float = 0.5) -> None:
        self.drive(x=0.0, y=0.0, turn=abs(speed))

    def turn_left(self, speed: float = 0.5) -> None:
        self.drive(x=0.0, y=0.0, turn=-abs(speed))

    def stop(self) -> None:
        for idx in (self.fl, self.fr, self.bl, self.br):
            if idx is not None and 0 <= idx < 8:
                self._motors_state[idx] = 0.0
        self._send_to_driver()

    def _send_to_driver(self) -> None:
        if hasattr(self.driver, '_motors'):
            for idx in (self.fl, self.fr, self.bl, self.br):
                if idx is not None and 0 <= idx < 8:
                    self.driver._motors[idx] = self._motors_state[idx]
            if hasattr(self.driver, '_send'):
                self.driver._send()
            elif hasattr(self.driver, 'send'):
                self.driver.send(motors=self.driver._motors)
        elif hasattr(self.driver, 'send'):
            self.driver.send(motors=self._motors_state)
