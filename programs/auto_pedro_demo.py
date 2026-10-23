import sys
import os

# Подключаем папку lib
_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from eternity import run_opmode, Paths, Pose


def init(robot):
    """Инициализация оборудования перед стартом матча."""
    # 1. Настройка меканум-шасси (порты 0, 1, 2, 3)
    robot.mecanum(
        fl=0, fr=2, bl=1, br=3,
        invert_fl=False, invert_fr=True,
        invert_bl=False, invert_br=True
    )

    # 2. Калибровка одометрии Pinpoint в начальную позицию поля (0 мм, 0 мм, 0°)
    if robot.pinpoint:
        robot.pinpoint.set_ticks_per_mm(forward=13.2629, strafe=13.2629)
        robot.pinpoint.reset_pose(x=0.0, y=0.0, heading=0.0)

    # 3. Начальное положение сервоприводов манипулятора
    robot.servo(0).set(-1.0)
    robot.servo(1).set(0.0)

    print("[PedroAuto] Инициализация завершена. Ожидание сигнала СТАРТ...")


def go(robot):
    """
    Основной автономный период на базе PedroLib.
    Демонстрация плавных кривых Безье, удержания угла и синхронного/асинхронного управления.
    """
    follower = robot.follower
    print("[PedroAuto] === СТАРТ АВТОНОМА С PEDROLIB ===")

    # -------------------------------------------------------------
    # Траектория 1: Быстрый заезд к игровому объекту по кривой Безье
    # Проходит через контрольные точки, плавно поворачивая нос робота к 45°
    # -------------------------------------------------------------
    path_to_sample = Paths.through(
        Pose(0.0, 0.0, 0.0),
        Pose(300.0, 500.0, 0.0),
        Pose(800.0, 1000.0, 0.0)
    ).linear_deg(start_deg=0.0, end_deg=45.0)

    print("[PedroAuto] Движение к игровому объекту по кривой Безье...")
    robot.follow(path_to_sample, timeout_sec=5.0)

    # Работа манипулятора
    print("[PedroAuto] Захват образца...")
    robot.servo(0).set(1.0)
    robot.sleep(0.4)

    # -------------------------------------------------------------
    # Траектория 2: Перемещение в зону сброса (Basket / Chamber)
    # Прямая линия с постоянной ориентацией 90°
    # -------------------------------------------------------------
    path_to_basket = Paths.line(
        Pose(800.0, 1000.0, 0.0),
        Pose(200.0, 1200.0, 0.0)
    ).constant_deg(90.0)

    print("[PedroAuto] Движение в зону сброса...")
    robot.follow(path_to_basket, timeout_sec=4.0)

    # Сброс образца
    print("[PedroAuto] Сброс образца...")
    robot.servo(0).set(-1.0)
    robot.sleep(0.3)

    # -------------------------------------------------------------
    # Траектория 3: Возврат на стартовую позицию задом (reverse_tangent)
    # -------------------------------------------------------------
    path_home = Paths.through(
        Pose(200.0, 1200.0, 0.0),
        Pose(400.0, 600.0, 0.0),
        Pose(0.0, 0.0, 0.0)
    ).constant_deg(0.0)

    print("[PedroAuto] Возврат на базу...")
    robot.follow(path_home, timeout_sec=5.0)

    print("[PedroAuto] === АВТОНОМ УСПЕШНО ЗАВЕРШЕН! ===")


if __name__ == "__main__":
    run_opmode(init, go)
