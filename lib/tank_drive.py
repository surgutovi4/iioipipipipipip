from typing import List, Union


class TankDrive:
    def __init__(
        self,
        driver,
        left_motors: Union[int, List[int]] = None,
        right_motors: Union[int, List[int]] = None,
        invert_left: Union[bool, List[bool]] = False,
        invert_right: Union[bool, List[bool]] = False,
    ):
        self.driver = driver
        self.left_motors = []
        self.right_motors = []
        self.left_inversions = []
        self.right_inversions = []

        self._motors_state = [0.0] * 8

        if left_motors is not None or right_motors is not None:
            self.configure_motors(left_motors, right_motors, invert_left, invert_right)

    def configure_motors(
        self,
        left_motors: Union[int, List[int]],
        right_motors: Union[int, List[int]],
        invert_left: Union[bool, List[bool]] = False,
        invert_right: Union[bool, List[bool]] = False,
    ) -> None:
        self.left_motors = [left_motors] if isinstance(left_motors, int) else list(left_motors or [])
        self.right_motors = [right_motors] if isinstance(right_motors, int) else list(right_motors or [])

        if isinstance(invert_left, bool):
            self.left_inversions = [-1.0 if invert_left else 1.0] * len(self.left_motors)
        else:
            self.left_inversions = [-1.0 if inv else 1.0 for inv in invert_left]

        if isinstance(invert_right, bool):
            self.right_inversions = [-1.0 if invert_right else 1.0] * len(self.right_motors)
        else:
            self.right_inversions = [-1.0 if inv else 1.0 for inv in invert_right]

    def tank_drive(self, left: float, right: float, speed_scale: float = 1.0) -> None:
        if not self.left_motors or not self.right_motors:
            print("[TankDrive] [!] Ошибка: Моторы не настроены! Вызовите configure_motors().")
            return

        scale = max(0.0, min(1.0, speed_scale))
        l_val = max(-1.0, min(1.0, float(left))) * scale
        r_val = max(-1.0, min(1.0, float(right))) * scale

        for idx, inv in zip(self.left_motors, self.left_inversions):
            if 0 <= idx < 8:
                self._motors_state[idx] = l_val * inv

        for idx, inv in zip(self.right_motors, self.right_inversions):
            if 0 <= idx < 8:
                self._motors_state[idx] = r_val * inv

        self._send_to_driver()

    def arcade_drive(self, throttle: float, turn: float, speed_scale: float = 1.0) -> None:
        l_pwr = throttle + turn
        r_pwr = throttle - turn

        max_mag = max(abs(l_pwr), abs(r_pwr))
        if max_mag > 1.0:
            l_pwr /= max_mag
            r_pwr /= max_mag

        self.tank_drive(l_pwr, r_pwr, speed_scale=speed_scale)

    def forward(self, speed: float = 0.5) -> None:
        self.tank_drive(speed, speed)

    def backward(self, speed: float = 0.5) -> None:
        self.tank_drive(-speed, -speed)

    def turn_right(self, speed: float = 0.5) -> None:
        self.tank_drive(speed, -speed)

    def turn_left(self, speed: float = 0.5) -> None:
        self.tank_drive(-speed, speed)

    def stop(self) -> None:
        for idx in self.left_motors + self.right_motors:
            if 0 <= idx < 8:
                self._motors_state[idx] = 0.0
        self._send_to_driver()

    def _send_to_driver(self) -> None:
        if hasattr(self.driver, '_motors'):
            for idx in self.left_motors + self.right_motors:
                if 0 <= idx < 8:
                    self.driver._motors[idx] = self._motors_state[idx]
            if hasattr(self.driver, '_send'):
                self.driver._send()
            elif hasattr(self.driver, 'send'):
                self.driver.send(motors=self.driver._motors)
        elif hasattr(self.driver, 'send'):
            self.driver.send(motors=self._motors_state)
