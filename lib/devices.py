class ServoDevice:
    def __init__(self, robot_sys, index: int, name: str = ""):
        self._robot = robot_sys
        self.index = index
        self.name = name
        self._last_target = 0.0

    def set(self, position: float) -> None:
        pos = max(-1.0, min(1.0, float(position)))
        if self._robot._servos[self.index] == pos:
            return
        self._last_target = pos
        self._robot._servos[self.index] = pos
        self._robot._send()

    def get(self) -> float:
        val = self._robot._servos[self.index]
        return 0.0 if val is None else val

    def toggle(self, pos_a: float = -1.0, pos_b: float = 1.0) -> float:
        current = self.get()
        if abs(current - pos_b) < abs(current - pos_a):
            target = pos_a
        else:
            target = pos_b

        self.set(target)
        return target

    def center(self) -> None:
        self.set(0.0)


class MotorDevice:
    def __init__(self, robot_sys, index: int, name: str = ""):
        self._robot = robot_sys
        self.index = index
        self.name = name

    def set(self, power: float) -> None:
        pwr = max(-1.0, min(1.0, float(power)))
        if self._robot._motors[self.index] == pwr:
            return
        self._robot._motors[self.index] = pwr
        self._robot._send()

    def get(self) -> float:
        return self._robot._motors[self.index]

    def stop(self) -> None:
        self.set(0.0)
