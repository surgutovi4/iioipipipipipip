import sys
import os
import time
import math

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from eternity import run_opmode, Robot, calculate_operator_vector
from camera import CameraServer, start_camera_server

CAMERA_ENABLED = True
CAMERA_PORT = 8080
CAMERA_FLIP_180 = True

CROSSHAIR_ENABLED = True
CROSSHAIR_SCALE = 1.0
CROSSHAIR_OFFSET_X = 0
CROSSHAIR_OFFSET_Y = 0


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

INVERT_MOTOR_0_FL = False
INVERT_MOTOR_1_BL = False
INVERT_MOTOR_2_FR = True
INVERT_MOTOR_3_BR = True

SERVO_PORT = 0
SERVO_DIRECTION = -1.0

MOTOR_PORT = 7
MOTOR_DIRECTION = -1.0

INTAKE_PORT = 5
INTAKE_DIRECT = 1

LEFTUP_PORT = 1
RIGHTUP_PORT = 3

LEFT_ANGLE = -0.11
RIGHT_ANGLE = 0.11

LEFT_BEGIN = 0.95
RIGHT_BEGIN = -0.95

SWAP_TRIGGERS = False

TOWERL_PORT = 9
TOWERR_PORT = 10

POSE1_LEFT_ANGLE = -0.97
POSE1_RIGHT_ANGLE = 0.97

POSE2_LEFT_ANGLE = -0.82
POSE2_RIGHT_ANGLE = 0.82

POSE3_LEFT_ANGLE = -0.7
POSE3_RIGHT_ANGLE = 0.7

CASCADES_PORT = 4
CASCADES_DIRECTION = 1.0


def init(robot: Robot):
    if CAMERA_ENABLED:
        robot.start_camera(
            port=CAMERA_PORT,
            flip_180=CAMERA_FLIP_180,
            crosshair_enabled=CROSSHAIR_ENABLED,
            crosshair_scale=CROSSHAIR_SCALE,
            crosshair_offset_x=CROSSHAIR_OFFSET_X,
            crosshair_offset_y=CROSSHAIR_OFFSET_Y,
        )

    robot.mecanum(
        fl=0, fr=2, bl=1, br=3,
        invert_fl=INVERT_MOTOR_0_FL,
        invert_fr=INVERT_MOTOR_2_FR,
        invert_bl=INVERT_MOTOR_1_BL,
        invert_br=INVERT_MOTOR_3_BR
    )

    robot.field_centric(invert_gyro=False)
    robot.reset_heading(0.0)
    print("[TeleOp] [🧭] Библиотека движения относительно оператора успешно подключена!")

    robot._servos[SERVO_PORT] = 0.0
    robot._servos[LEFTUP_PORT] = LEFT_BEGIN
    robot._servos[RIGHTUP_PORT] = RIGHT_BEGIN
    robot._servos[TOWERL_PORT] = POSE1_LEFT_ANGLE
    robot._servos[TOWERR_PORT] = POSE1_RIGHT_ANGLE
    robot._send()

    robot.motor(MOTOR_PORT).stop()
    robot.motor(INTAKE_PORT).stop()


def go(robot: Robot):
    configured = False
    rate_limiter_y = SlewRateLimiter(rate_limit=9.0)
    rate_limiter_x = SlewRateLimiter(rate_limit=9.0)
    rate_limiter_turn = SlewRateLimiter(rate_limit=12.0)
    last_debug_time = 0.0

    intake_active = False
    ball_motor_active = False
    upper_active = False

    servo_grab_active = False
    servo_grab_stop_time = 0.0

    print("[TeleOp] Цикл управления запущен. Опрос геймпада...")

    while robot.is_running():
        d1 = robot.driver1

        if d1 and d1.js:
            if not configured:
                d1.set_deadzone(0.05).set_curve(1.4)
                configured = True
                print(f"[TeleOp] [OK] Геймпад готов к работе: {d1.get_name()}")

            if d1.b_pressed:
                robot.reset_heading(0.0)
                print("[TeleOp] [🧭] Угол оператора сброшен в 0.0° (направление прямо)!")

            raw_y = d1.left_stick_y
            raw_x = d1.left_stick_x
            raw_turn = d1.right_stick_x

            smooth_y = rate_limiter_y.calculate(raw_y)
            smooth_x = rate_limiter_x.calculate(raw_x)
            smooth_turn = rate_limiter_turn.calculate(raw_turn)

            lt_val = d1.rt if SWAP_TRIGGERS else d1.lt
            rt_val = d1.lt if SWAP_TRIGGERS else d1.rt

            if lt_val > 0.05:
                speed_scale = 0.80 - (0.25 * lt_val)
            elif rt_val > 0.05:
                speed_scale = 0.80 + (0.20 * rt_val)
            else:
                speed_scale = 0.80

            robot.drive(
                x=smooth_x,
                y=smooth_y,
                turn=smooth_turn,
                speed_scale=speed_scale
            )

            now = time.time()
            if now - last_debug_time > 1.5:
                if abs(smooth_x) > 0.05 or abs(smooth_y) > 0.05 or abs(smooth_turn) > 0.05:
                    theta = robot.get_heading()
                    x2, y2 = calculate_operator_vector(smooth_x, smooth_y, theta)
                    print(
                        f"[TeleOp] θ={theta:+6.1f}° | "
                        f"Стик (x1, y1)=({smooth_x:+.2f}, {smooth_y:+.2f}) -> "
                        f"Робот (x2, y2)=({x2:+.2f}, {y2:+.2f}) | Turn={smooth_turn:+.2f}"
                    )
                    last_debug_time = now

            if d1.dpad_left_pressed:
                robot.servo(TOWERL_PORT).set(POSE1_LEFT_ANGLE)
                robot.servo(TOWERR_PORT).set(POSE1_RIGHT_ANGLE)
            elif d1.dpad_down_pressed:
                robot.servo(TOWERL_PORT).set(POSE2_LEFT_ANGLE)
                robot.servo(TOWERR_PORT).set(POSE2_RIGHT_ANGLE)
            elif d1.dpad_right_pressed:
                robot.servo(TOWERL_PORT).set(POSE3_LEFT_ANGLE)
                robot.servo(TOWERR_PORT).set(POSE3_RIGHT_ANGLE)

            if d1.y_pressed:
                intake_active = not intake_active
                if intake_active:
                    robot.motor(INTAKE_PORT).set(INTAKE_DIRECT)
                else:
                    robot.motor(INTAKE_PORT).stop()

            if d1.a_pressed:
                servo_grab_active = True
                servo_grab_stop_time = time.time() + 1.0
                robot.servo(SERVO_PORT).set(SERVO_DIRECTION)

            if servo_grab_active and time.time() >= servo_grab_stop_time:
                robot.servo(SERVO_PORT).set(0.0)
                servo_grab_active = False

            if d1.dpad_up_pressed:
                upper_active = not upper_active
                if upper_active:
                    robot.servo(LEFTUP_PORT).set(LEFT_ANGLE)
                    robot.servo(RIGHTUP_PORT).set(RIGHT_ANGLE)
                else:
                    robot.servo(LEFTUP_PORT).set(LEFT_BEGIN)
                    robot.servo(RIGHTUP_PORT).set(RIGHT_BEGIN)

            if d1.x_pressed:
                ball_motor_active = not ball_motor_active
                if ball_motor_active:
                    robot.motor(MOTOR_PORT).set(0.27 * MOTOR_DIRECTION)
                else:
                    robot.motor(MOTOR_PORT).stop()

            if d1.lb:
                robot.motor(CASCADES_PORT).set(CASCADES_DIRECTION)
            elif d1.rb:
                robot.motor(CASCADES_PORT).set(-CASCADES_DIRECTION)
            else:
                robot.motor(CASCADES_PORT).stop()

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
