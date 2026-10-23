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
        self.rate_limit = rate_limit  # Максимальное изменение значения в секунду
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


# Настройка направления вращения моторов
INVERT_MOTOR_0_FL = True   # Мотор 0: Левый перед
INVERT_MOTOR_1_BL = True   # Мотор 1: Левый зад
INVERT_MOTOR_2_FR = False  # Мотор 2: Правый перед
INVERT_MOTOR_3_BR = False  # Мотор 3: Правый зад

FORWARD_SCALE = 0.5


def drive_balanced(robot: Robot, x: float, y: float, turn: float, speed_scale: float = 1.0):
    """
    Поколесный расчет меканум-кинематики с балансировкой скорости:
    колеса, едущие вперед, умножаются на FORWARD_SCALE (0.5), чтобы уравнять их со скоростью назад.
    """
    chassis = robot._chassis
    if chassis is None:
        return

    fl = y + x + turn
    fr = y - x - turn
    bl = y - x + turn
    br = y + x - turn

    max_mag = max(abs(fl), abs(fr), abs(bl), abs(br))
    if max_mag > 1.0:
        fl /= max_mag
        fr /= max_mag
        bl /= max_mag
        br /= max_mag

    scale = max(0.0, min(1.0, speed_scale))
    fl *= scale
    fr *= scale
    bl *= scale
    br *= scale

    if fl > 0.0:
        fl *= FORWARD_SCALE
    if fr > 0.0:
        fr *= FORWARD_SCALE
    if bl > 0.0:
        bl *= FORWARD_SCALE
    if br > 0.0:
        br *= FORWARD_SCALE

    fl_pwr = fl * chassis.inv_fl
    fr_pwr = fr * chassis.inv_fr
    bl_pwr = bl * chassis.inv_bl
    br_pwr = br * chassis.inv_br

    chassis._motors_state[chassis.fl] = fl_pwr
    chassis._motors_state[chassis.fr] = fr_pwr
    chassis._motors_state[chassis.bl] = bl_pwr
    chassis._motors_state[chassis.br] = br_pwr
    chassis._send_to_driver()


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
                drive_balanced(robot, 0.0, 0.0, 0.0)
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

            # Отправка в сбалансированную меканум-кинематику
            drive_balanced(
                robot=robot,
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
            drive_balanced(robot, 0.0, 0.0, 0.0)

        robot.sleep(0.02)


if __name__ == "__main__":
    run_opmode(init, go)
