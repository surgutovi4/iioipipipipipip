import sys
import os
import time
import math

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from eternity import run_opmode, Robot


class SlewRateLimiter:
    """
    Ограничитель скорости изменения сигнала (Rate Limiter).
    Предотвращает резкие рывки моторов, пробуксовку колес и удары в редукторах.
    """
    def __init__(self, rate_limit: float, initial: float = 0.0):
        self.rate_limit = rate_limit  # Максимальное изменение значения в секунду (например, 2.5 = от 0 до 1 за 0.4 сек)
        self.current = initial
        self.last_time = time.time()

    def calculate(self, target: float) -> float:
        now = time.time()
        dt = max(0.001, min(0.1, now - self.last_time))
        self.last_time = now

        max_step = self.rate_limit * dt
        diff = target - self.current

        if diff > max_step:
            self.current += max_step
        elif diff < -max_step:
            self.current -= max_step
        else:
            self.current = target

        return self.current

    def reset(self, val: float = 0.0):
        self.current = val
        self.last_time = time.time()


INVERT_MOTOR_0_FL = False  # Мотор 0: Левый перед
INVERT_MOTOR_1_BL = False  # Мотор 1: Левый зад
INVERT_MOTOR_2_FR = True   # Мотор 2: Правый перед (обычно развернут на 180°)
INVERT_MOTOR_3_BR = True   # Мотор 3: Правый зад   (обычно развернут на 180°)


def init(robot: Robot):

    robot.mecanum(
        fl=0, fr=2, bl=1, br=3,
        invert_fl=INVERT_MOTOR_0_FL,
        invert_fr=INVERT_MOTOR_2_FR,
        invert_bl=INVERT_MOTOR_1_BL,
        invert_br=INVERT_MOTOR_3_BR
    )


def go(robot: Robot):
    configured = False
    rate_limiter_y = SlewRateLimiter(rate_limit=3.0)
    rate_limiter_x = SlewRateLimiter(rate_limit=3.0)
    rate_limiter_turn = SlewRateLimiter(rate_limit=4.0)

    last_debug_time = 0.0

    print("[TeleOp] Цикл управления запущен. Опрос геймпада...")

    while robot.is_running():
        d1 = robot.driver1

        if d1 and d1.js:
            if not configured:
                d1.set_deadzone(0.06).set_curve(1.8)
                configured = True
                print(f"[TeleOp] [OK] Геймпад готов к работе: {d1.get_name()}")

            if d1.b_pressed:
                rate_limiter_y.reset(0.0)
                rate_limiter_x.reset(0.0)
                rate_limiter_turn.reset(0.0)
                robot.drive(0.0, 0.0, 0.0)
                print("[TeleOp] Быстрый стоп (кнопка B)!")
                robot.sleep(0.05)
                continue

            raw_y = d1.left_stick_y
            raw_x = d1.left_stick_x
            raw_turn = d1.right_stick_x

            # Пропуск через Slew Rate Limiter (устранение дерганий)
            smooth_y = rate_limiter_y.calculate(raw_y)
            smooth_x = rate_limiter_x.calculate(raw_x)
            smooth_turn = rate_limiter_turn.calculate(raw_turn)

            if d1.lb:
                speed_scale = 0.30
            else:
                speed_scale = 0.65 + (0.35 * d1.rt)

            # Отправка в меканум-кинематику
            robot.drive(
                x=smooth_x,
                y=smooth_y,
                turn=smooth_turn,
                speed_scale=speed_scale
            )

            # Вывод тяги в консоль (раз в секунду при активном стике)
            now = time.time()
            if abs(smooth_x) > 0.05 or abs(smooth_y) > 0.05 or abs(smooth_turn) > 0.05:
                if now - last_debug_time > 1.0:
                    print(f"[TeleOp] Движение: X={smooth_x:+.2f}, Y={smooth_y:+.2f}, Turn={smooth_turn:+.2f} | Скорость={speed_scale*100:.0f}%")
                    last_debug_time = now

        else:
            now = time.time()
            if now - last_debug_time > 2.0:
                print("[TeleOp] [!] Геймпад не обнаружен! Подключите геймпад к Raspberry Pi или нажмите Start+A.")
                last_debug_time = now

            rate_limiter_y.reset(0.0)
            rate_limiter_x.reset(0.0)
            rate_limiter_turn.reset(0.0)
            robot.drive(0.0, 0.0, 0.0)

        robot.sleep(0.02)


if __name__ == "__main__":
    run_opmode(init, go)
