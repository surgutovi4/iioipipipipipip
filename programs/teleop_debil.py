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
SERVO_PORT = 0
SERVO_DIRECTION = -1.0

MOTOR_PORT = 4
MOTOR_DIRECTION = -1.0

INTAKE_PORT = 5
INTAKE_DIRECT = 1

LEFTUP_PORT = 1
RIGHTUP_PORT = 3

LEFT_ANGLE = 0
RIGHT_ANGLE = 0

LEFT_BEGIN = -0.9
RIGHT_BEGIN = 0.9

TOWER_PORT = 5


def init(robot: Robot):

    robot.mecanum(
        fl=0, fr=2, bl=1, br=3,
        invert_fl=INVERT_MOTOR_0_FL,
        invert_fr=INVERT_MOTOR_2_FR,
        invert_bl=INVERT_MOTOR_1_BL,
        invert_br=INVERT_MOTOR_3_BR
    )


    robot._servos[SERVO_PORT] = 0.0
    robot._servos[LEFTUP_PORT] = LEFT_BEGIN    # -1 (0° - ВНИЗУ)
    robot._servos[RIGHTUP_PORT] = RIGHT_BEGIN  #  1 (180° - ВНИЗУ)

        # 2. Отправляем ОДИН готовый пакет, в котором сервы уже стоят СНИЗУ:
    robot._send()

    robot.motor(MOTOR_PORT).stop()
    robot.motor(INTAKE_PORT).stop()


def go(robot: Robot):
    configured = False
    rate_limiter_y = SlewRateLimiter(rate_limit=9.0)
    rate_limiter_x = SlewRateLimiter(rate_limit=9.0)
    rate_limiter_turn = SlewRateLimiter(rate_limit=12.0)
    cr_servo_speed = 0.0
    last_debug_time = 0.0

    intake_active = False
    ball_motor_active = False
    upper_active = False

    print("[TeleOp] Цикл управления запущен. Опрос геймпада...")

    while robot.is_running():
        d1 = robot.driver1

        if d1 and d1.js:
            if not configured:
                d1.set_deadzone(0.05).set_curve(1.4)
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
            raw_x = -(d1.left_stick_x)
            raw_turn = d1.right_stick_x

            # Пропуск через Slew Rate Limiter (устранение дерганий)
            smooth_y = rate_limiter_y.calculate(raw_y)
            smooth_x = rate_limiter_x.calculate(raw_x)
            smooth_turn = rate_limiter_turn.calculate(raw_turn)

            if d1.lt > 0.05:
                speed_scale = 0.80 - (0.25 * d1.lt)
            elif d1.rt > 0.05:
                speed_scale = 0.80 + (0.20 * d1.rt)
            else:
                speed_scale = 0.80

            # Отправка в кинематику
            robot.drive(
                x=smooth_x,
                y=smooth_y,
                turn=smooth_turn,
                speed_scale=speed_scale
            )

            if d1.x_pressed: 
                intake_active = not intake_active
                if intake_active:
                    robot.servo(SERVO_PORT).set(SERVO_DIRECTION)
                    robot.motor(INTAKE_PORT).set(INTAKE_DIRECT)
                else:
                    robot.servo(SERVO_PORT).set(0.0)
                    robot.motor(INTAKE_PORT).stop()

            if d1.dpad_up_pressed:
                upper_active = not upper_active
                if upper_active:
                    robot.servo(LEFTUP_PORT).set(LEFT_ANGLE)
                    robot.servo(RIGHTUP_PORT).set(RIGHT_ANGLE)
                else:
                    robot.servo(LEFTUP_PORT).set(LEFT_BEGIN)
                    robot.servo(RIGHTUP_PORT).set(RIGHT_BEGIN)

            if d1.lb_pressed:
                ball_motor_active = not ball_motor_active
                if ball_motor_active:
                    robot.motor(MOTOR_PORT).set(0.65 * MOTOR_DIRECTION)
                else:
                    robot.motor(MOTOR_PORT).stop()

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

        robot.sleep(0.01)


if __name__ == "__main__":
    run_opmode(init, go)
