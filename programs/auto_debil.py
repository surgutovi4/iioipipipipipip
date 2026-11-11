import sys
import os
import time
import math

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from eternity import run_opmode, Robot
from PedroLib.controllers.pid import PIDController

TICKS_PER_CM = 131.4
TICKS_PER_MM = TICKS_PER_CM / 10.0

OFFSET_STR_CM_PER_DEG = 21.26 / 90.0   # 0.2362 см на 1° поворота (21.26 см на 90°)
OFFSET_FWD_CM_PER_DEG = 2.00 / 90.0    # 0.0222 см на 1° поворота (2.00 см на 90°)

_robot = None
_accumulated_turn_deg = 0.0


def cm_to_ticks(cm: float) -> int:
    """Перевод расстояния из сантиметров в тики энкодера."""
    return int(round(cm * TICKS_PER_CM))


def ticks_to_cm(ticks: float) -> float:
    """Перевод тиков энкодера в сантиметры."""
    return float(ticks) / TICKS_PER_CM


def drive_cm(cm: float, speed: float = 0.65, timeout: float = 4.5, robot: Robot = None):
    """
    Движение вперед (cm > 0) или назад (cm < 0) на заданное расстояние в см.
    Автоматически учитывает паразитную прокрутку одометра при поворотах.
    """
    global _accumulated_turn_deg
    r = robot or _robot
    if not r or not r.pinpoint:
        print("[drive_cm] [!] Ошибка: Pinpoint недоступен!")
        return

    # Автоматическая компенсация смещения одометра после поворота
    if abs(_accumulated_turn_deg) > 0.5:
        if cm > 0:
            comp_cm = -_accumulated_turn_deg * OFFSET_FWD_CM_PER_DEG
            effective_cm = abs(cm) + comp_cm
        else:
            comp_cm = _accumulated_turn_deg * OFFSET_FWD_CM_PER_DEG
            effective_cm = - (abs(cm) + comp_cm)
        print(f"[drive_cm] Задано: {cm:+.1f} см | Поправка за поворот {_accumulated_turn_deg:+.1f}°: {comp_cm:+.2f} см | Итог: {effective_cm:+.2f} см")
        _accumulated_turn_deg = 0.0
    else:
        effective_cm = cm

    # PID для движения по одометрии:
    pid_drive = PIDController(kp=0.029, ki=0.0005, kd=0.0065, max_integral=0.08)

    target_ticks = cm_to_ticks(effective_cm)
    start_ticks = r.pinpoint.get_forward_ticks()
    target_pos = start_ticks + target_ticks
    target_heading = r.pinpoint.get_heading()

    start_t = time.time()
    settle_count = 0

    while r.is_running() and (time.time() - start_t < timeout):
        cur_ticks = r.pinpoint.get_forward_ticks()
        err_ticks = target_pos - cur_ticks
        err_cm = ticks_to_cm(err_ticks)

        if abs(err_cm) <= 0.5:
            settle_count += 1
            if settle_count >= 3:
                break
        else:
            settle_count = 0

        pwr = pid_drive.calculate(target_pos, err_cm)
        pwr = max(-speed, min(speed, pwr))

        if abs(pwr) < 0.13 and abs(err_cm) > 0.5:
            pwr = math.copysign(0.13, pwr)

        cur_h = r.pinpoint.get_heading()
        h_err = (target_heading - cur_h + 180.0) % 360.0 - 180.0
        turn_corr = -h_err * 0.015

        r.drive(x=0.0, y=pwr, turn=turn_corr)
        time.sleep(0.01)

    r.drive(0.0, 0.0, 0.0)


def turn_deg(target_deg: float, speed: float = 0.55, timeout: float = 3.5, robot: Robot = None):
    """
    Поворот на заданный абсолютный угол в градусах [-180..+180]°:
    Положительный угол (+) — поворот НАЛЕВО (против часовой стрелки, CCW).
    Отрицательный угол (-) — поворот НАПРАВО (по часовой стрелке, CW).
    """
    global _accumulated_turn_deg
    r = robot or _robot
    if not r or not r.pinpoint:
        print("[turn_deg] [!] Ошибка: Pinpoint недоступен!")
        return

    start_h = r.pinpoint.get_heading()

    # PID для поворота по гироскопу:
    pid_turn = PIDController(kp=0.032, ki=0.0008, kd=0.0018, max_integral=0.06)

    start_t = time.time()
    settle_count = 0

    while r.is_running() and (time.time() - start_t < timeout):
        cur_h = r.pinpoint.get_heading()
        err_deg = (target_deg - cur_h + 180.0) % 360.0 - 180.0

        if abs(err_deg) <= 1.0:
            settle_count += 1
            if settle_count >= 3:
                break
        else:
            settle_count = 0

        gyro_rate = r.pinpoint.get_gyro_rate()
        pwr = pid_turn.calculate(target_deg, err_deg, derivative=gyro_rate)
        pwr = max(-speed, min(speed, pwr))

        if abs(pwr) < 0.12 and abs(err_deg) > 1.0:
            pwr = math.copysign(0.12, pwr)

        r.drive(x=0.0, y=0.0, turn=-pwr)
        time.sleep(0.01)

    r.drive(0.0, 0.0, 0.0)

    # Учитываем фактически совершенный угол поворота
    end_h = r.pinpoint.get_heading()
    actual_turn = (end_h - start_h + 180.0) % 360.0 - 180.0
    _accumulated_turn_deg += actual_turn
    print(f"[turn_deg] [OK] Поворот на {target_deg:.1f}° выполнен (дельта: {actual_turn:+.1f}°, накоплено: {_accumulated_turn_deg:+.1f}°)")


def strafe_cm(cm: float, speed: float = 0.65, timeout: float = 4.5, robot: Robot = None):
    """
    Боковое движение (стрейф) на заданное расстояние в см:
    cm < 0: стрейф ВЛЕВО.
    cm > 0: стрейф ВПРАВО.
    Автоматически учитывает паразитную прокрутку одометра при поворотах.
    """
    global _accumulated_turn_deg
    r = robot or _robot
    if not r or not r.pinpoint:
        print("[strafe_cm] [!] Ошибка: Pinpoint недоступен!")
        return

    # Автоматическая компенсация смещения одометра после поворота
    if abs(_accumulated_turn_deg) > 0.5:
        if cm < 0:
            comp_cm = _accumulated_turn_deg * OFFSET_STR_CM_PER_DEG
            effective_cm = - (abs(cm) + comp_cm)
        else:
            comp_cm = -_accumulated_turn_deg * OFFSET_STR_CM_PER_DEG
            effective_cm = + (abs(cm) + comp_cm)
        print(f"[strafe_cm] Задано: {cm:+.1f} см | Поправка за поворот {_accumulated_turn_deg:+.1f}°: {comp_cm:+.2f} см | Итог: {effective_cm:+.2f} см")
        _accumulated_turn_deg = 0.0
    else:
        effective_cm = cm

    # PID для бокового стрейфа:
    pid_strafe = PIDController(kp=0.035, ki=0.001, kd=0.0035, max_integral=0.08)

    target_ticks = cm_to_ticks(effective_cm)
    start_ticks = r.pinpoint.get_strafe_ticks()
    target_pos = start_ticks + target_ticks
    target_heading = r.pinpoint.get_heading()

    start_t = time.time()
    settle_count = 0

    while r.is_running() and (time.time() - start_t < timeout):
        cur_ticks = r.pinpoint.get_strafe_ticks()
        err_ticks = target_pos - cur_ticks
        err_cm = ticks_to_cm(err_ticks)

        # Зона остановки: ошибка менее 0.8 см
        if abs(err_cm) <= 0.8:
            settle_count += 1
            if settle_count >= 3:
                break
        else:
            settle_count = 0

        pwr = pid_strafe.calculate(target_pos, err_cm)
        pwr = max(-speed, min(speed, pwr))

        # Преодоление повышенного трения роликов при стрейфе
        if abs(pwr) < 0.15 and abs(err_cm) > 0.8:
            pwr = math.copysign(0.15, pwr)

        # Стабилизация угла во время стрейфа
        cur_h = r.pinpoint.get_heading()
        h_err = (target_heading - cur_h + 180.0) % 360.0 - 180.0
        turn_corr = -h_err * 0.018

        r.drive(x=pwr, y=0.0, turn=turn_corr)
        time.sleep(0.01)

    r.drive(0.0, 0.0, 0.0)


def strafe_left_cm(cm: float, speed: float = 0.65, timeout: float = 4.5, robot: Robot = None):
    """Стрейф ВЛЕВО на заданное расстояние в см."""
    strafe_cm(-abs(cm), speed=speed, timeout=timeout, robot=robot)


def strafe_right_cm(cm: float, speed: float = 0.65, timeout: float = 4.5, robot: Robot = None):
    """Стрейф ВПРАВО на заданное расстояние в см."""
    strafe_cm(abs(cm), speed=speed, timeout=timeout, robot=robot)


# ===================== АСИНХРОННЫЕ ДЕЙСТВИЯ (ФОНОВЫЕ ПОТОКИ) =====================

def async_motor(port: int, speed: float, duration: float = None, robot: Robot = None):
    """
    Асинхронный запуск мотора (не блокирует движение шасси):
    :param port: номер порта мотора (0..7)
    :param speed: мощность (-1.0 .. 1.0)
    :param duration: время работы в секундах (если None — крутится бесконечно)
    """
    r = robot or _robot
    if r:
        r.motor(port).set(speed, duration=duration)


def async_servo(port: int, position: float, duration: float = None, reset_to: float = None, robot: Robot = None):
    """
    Асинхронное управление сервоприводом:
    :param port: номер порта серво (0..11)
    :param position: позиция (-1.0 .. 1.0)
    :param duration: время удержания в секундах (если None — остаётся навсегда)
    :param reset_to: позиция для возврата (по умолчанию — в позицию до вызова)
    """
    r = robot or _robot
    if r:
        r.servo(port).set(position, duration=duration, reset_to=reset_to)


# ===================== ИНИЦИАЛИЗАЦИЯ И СТАРТ =====================

def init(robot: Robot):
    global _robot, _accumulated_turn_deg
    _robot = robot
    _accumulated_turn_deg = 0.0

    # Настройка моторов меканум-шасси (инверсия правой стороны)
    robot.mecanum(
        fl=0, fr=2, bl=1, br=3,
        invert_fl=False, invert_fr=True, invert_bl=False, invert_br=True
    )

    # Настройка одометрии Pinpoint
    if robot.pinpoint:
        robot.pinpoint.set_ticks_per_mm(TICKS_PER_MM, TICKS_PER_MM)
        robot.pinpoint.setEncoderDirections(1, -1)
        robot.pinpoint.set_pod_offsets(135.32, 12.72)
        robot.pinpoint.reset_pose(0.0, 0.0, 0.0)
        print(f"[AutoDebil] Одометрия настроена: {TICKS_PER_CM} тиков/см ({TICKS_PER_MM:.4f} тиков/мм)")

    robot.servo(8).set(1.0)
    robot.servo(7).set(-0.7)


def go(robot: Robot):
    async_motor(port=4, speed=1.0, duration=15.0)

    robot.servo(8).set(-0.1)
    turn_deg(-7.0, speed=1.0, timeout=0.5, robot=robot)
    drive_cm(-76, speed=1.0, timeout=1, robot=robot)
    robot.servo(7).set(0.35)
    time.sleep(0.2)
    robot.servo(8).set(0.6)
    time.sleep(0.2)
    drive_cm(30.0, speed=1.0, timeout=1.2, robot=robot)
    turn_deg(-135, speed=1.0, timeout=1.2, robot=robot)
    time.sleep(0.2)
    robot.servo(8).set(0.1)
    time.sleep(1.0)
    robot.servo(7).set(-0.55)
    robot.servo(8).set(0.72)


if __name__ == "__main__":
    run_opmode(init, go)
