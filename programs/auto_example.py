import sys
import os

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from eternity import run_opmode


def init(robot):
    robot.mecanum(
        fl=0, fr=2, bl=1, br=3,
        invert_fl=False, invert_fr=True,
        invert_bl=False, invert_br=True
    )

    if robot.pinpoint:
        robot.pinpoint.reset_pose(x=0.0, y=0.0, heading=0.0)

    robot.servo(0).set(-1.0)
    robot.servo(1).set(0.0)

    print("[Auto] Автоном готов. Ожидание сигнала СТАРТ...")


def go(robot):
    nav = robot.navigator

    print("[Auto] СТАРТ АВТОНОМНОГО МАРШРУТА!")

    nav.move_to(x=0, y=1000, heading=0.0, max_speed=0.7, timeout_sec=4.0)
    robot.sleep(0.1)

    robot.servo(0).set(1.0)
    robot.sleep(0.5)

    nav.move_to(x=600, y=1000, heading=90.0, max_speed=0.6, timeout_sec=4.0)
    robot.sleep(0.1)

    nav.move_to(x=0, y=0, heading=0.0, max_speed=0.8, timeout_sec=5.0)

    print("[Auto] Автономный маршрут успешно завершен!")


if __name__ == "__main__":
    run_opmode(init, go)
