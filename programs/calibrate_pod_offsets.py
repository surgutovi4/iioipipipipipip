"""
Eternity Control Hub 2.0 — Утилита калибровки смещения одометров (Pod Offsets).
==============================================================================
Замеряет паразитную прокрутку продольного (Forward) и поперечного (Strafe) 
одометров при вращении робота на месте (метод 10 оборотов = 3600°).

Запуск:
  python3 programs/calibrate_pod_offsets.py

Инструкция:
  1. Поставьте робота на ровную плитку поля и выровняйте по линии/метке.
  2. Запустите скрипт.
  3. Медленно поверните робота руками строго вокруг центра на 10 полных оборотов
     ВЛЕВО (против часовой стрелки, CCW) и верните ровно в исходную метку.
  4. Нажмите Ctrl+C (или Enter) для завершения замера.
  5. Скрипт мгновенно выдаст:
     - Накрученные тики за 10 оборотов
     - Погрешность на 1 градус поворота
     - Погрешность на поворот 90° (в тиках и в сантиметрах)
     - Физическое смещение одометров от центра (в мм)
"""

import sys
import os
import time
import math

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from eternity import run_opmode, Robot
from pinpoint import Pinpoint

# Коэффициенты одометрии из auto_debil.py
TICKS_PER_CM = 131.4
TICKS_PER_MM = TICKS_PER_CM / 10.0  # 13.14


def run_calibration(pinpoint: Pinpoint):
    print("\n" + "=" * 70)
    print(" 🧭 КАЛИБРОВКА СМЕЩЕНИЯ ОДОМЕТРОВ (POD OFFSETS)")
    print("=" * 70)
    print("ИНСТРУКЦИЯ:")
    print(" 1. Выровняйте робота по метке/линии на полу.")
    print(" 2. Медленно поверните робота руками на 10 полных оборотов")
    print("    ВЛЕВО (против часовой стрелки, CCW) строго вокруг его центра.")
    print(" 3. Выставьте нос робота точно в ту же метку, что и в начале.")
    print(" 4. Нажмите Ctrl+C (или Enter) для расчета ошибки.\n")
    print("Сброс датчика и старт замера через 1 секунду...")
    time.sleep(1.0)

    # Настройка инверсии стрейфа, как в auto_debil.py
    pinpoint.setEncoderDirections(1, -1)
    pinpoint.set_ticks_per_mm(TICKS_PER_MM, TICKS_PER_MM)
    pinpoint.reset_pose(0.0, 0.0, 0.0)
    time.sleep(0.4)

    start_fwd, start_str = pinpoint.get_ticks()
    start_heading = pinpoint.get_heading()
    prev_heading = start_heading
    cumulative_heading_deg = 0.0

    print("=" * 70)
    print("🟢 ЗАМЕР ПОШЕЛ! Вращайте робота ВЛЕВО на 10 оборотов...")
    print("   (Для завершения нажмите Ctrl+C)")
    print("=" * 70)

    last_print = 0.0

    try:
        while True:
            cur_fwd, cur_str = pinpoint.get_ticks()
            cur_h = pinpoint.get_heading()

            # Расчет непрерывного угла гироскопа (учет переходов через +-180°)
            dh = (cur_h - prev_heading + 180.0) % 360.0 - 180.0
            cumulative_heading_deg += dh
            prev_heading = cur_h

            rotations_gyro = cumulative_heading_deg / 360.0

            dfwd = cur_fwd - start_fwd
            dstr = cur_str - start_str

            now = time.time()
            if now - last_print >= 0.1:
                last_print = now
                sys.stdout.write(
                    f"\r🔄 Оборотов по гироскопу: {rotations_gyro:5.2f} / 10 | "
                    f"Fwd Ticks: {dfwd:+7d} | Str Ticks: {dstr:+7d}  "
                )
                sys.stdout.flush()

            time.sleep(0.02)

    except KeyboardInterrupt:
        pass

    # Финальные значения
    end_fwd, end_str = pinpoint.get_ticks()
    total_fwd_ticks = end_fwd - start_fwd
    total_str_ticks = end_str - start_str

    # Если гироскоп накрутил близко к 10 оборотам (например, 9.5 .. 10.5),
    # используем эталонные 10 оборотов (3600.0 градусов)
    target_rotations = 10.0
    total_degrees = target_rotations * 360.0  # 3600°
    total_radians = target_rotations * 2.0 * math.pi

    # Погрешность на 1 градус поворота
    ticks_per_deg_fwd = total_fwd_ticks / total_degrees
    ticks_per_deg_str = total_str_ticks / total_degrees

    # Ошибка на поворот 90 градусов
    err_90_fwd_ticks = ticks_per_deg_fwd * 90.0
    err_90_str_ticks = ticks_per_deg_str * 90.0
    err_90_fwd_cm = err_90_fwd_ticks / TICKS_PER_CM
    err_90_str_cm = err_90_str_ticks / TICKS_PER_CM

    # Физическое плечо (смещение колесика от центра вращения робота) в мм
    # Длина дуги L = R * theta => R = L / theta
    fwd_arc_mm = float(total_fwd_ticks) / TICKS_PER_MM
    str_arc_mm = float(total_str_ticks) / TICKS_PER_MM

    # По формуле Pinpoint кинематики:
    # d_fwd = Y_offset * theta => Y_offset = d_fwd / theta
    # d_str = -X_offset * theta => X_offset = -d_str / theta
    y_offset_mm = fwd_arc_mm / total_radians
    x_offset_mm = -str_arc_mm / total_radians

    print("\n\n" + "=" * 70)
    print(" 📊 РЕЗУЛЬТАТЫ ЗАМЕРА (ДЛЯ 10 ОБОРОТОВ = 3600°)")
    print("=" * 70)
    print(f" 🔹 Накручено за 10 оборотов:")
    print(f"      • Продольный одометр (Forward): {total_fwd_ticks:+d} тиков")
    print(f"      • Поперечный одометр (Strafe):  {total_str_ticks:+d} тиков")
    print("-" * 70)
    print(f" 🔹 Погрешность на 1 градус вращения:")
    print(f"      • Forward: {ticks_per_deg_fwd:+.4f} тиков/град")
    print(f"      • Strafe:  {ticks_per_deg_str:+.4f} тиков/град")
    print("-" * 70)
    print(f" 🎯 ПОГРЕШНОСТЬ НА ПОВОРОТ 90° (НАЛЕВО):")
    print(f"      • Forward: {err_90_fwd_ticks:+.1f} тиков  -->  {err_90_fwd_cm:+.2f} см")
    print(f"      • Strafe:  {err_90_str_ticks:+.1f} тиков  -->  {err_90_str_cm:+.2f} см")
    print("-" * 70)
    print(f" 📐 ВЫЧИСЛЕННЫЕ СМЕЩЕНИЯ ОДОМЕТРОВ (POD OFFSETS):")
    print(f"      • X Offset (для поперечного): {x_offset_mm:+.2f} мм ({x_offset_mm/10.0:+.2f} см)")
    print(f"      • Y Offset (для продольного): {y_offset_mm:+.2f} мм ({y_offset_mm/10.0:+.2f} см)")
    print("=" * 70)
    print("\nКАК ИСПОЛЬЗОВАТЬ ЭТИ ЧИСЛА В auto_debil.py:")
    print(" Вариант 1 (автоматическая компенсация через Pinpoint):")
    print(f"   robot.pinpoint.set_pod_offsets({x_offset_mm:.1f}, {y_offset_mm:.1f})")
    print("\n Вариант 2 (ручная поправка дистанции):")
    if abs(err_90_str_cm) > 0.1:
        corr_cm = -err_90_str_cm
        sign_str = "+" if corr_cm > 0 else "-"
        print(f"   После поворота на 90° налево стрейф недоезжает на {abs(err_90_str_cm):.2f} см.")
        print(f"   Нужно добавить к дистанции стрейфа: 100.0 {sign_str} {abs(corr_cm):.2f} см.")
    print("=" * 70 + "\n")


def init(robot: Robot):
    pass


def go(robot: Robot):
    if robot.pinpoint:
        run_calibration(robot.pinpoint)
    else:
        print("[!] Ошибка: Pinpoint недоступен!")


if __name__ == "__main__":
    if os.environ.get("ETERNITY_MATCH_MODE") == "1":
        run_opmode(init, go)
    else:
        pin = Pinpoint()
        try:
            time.sleep(0.3)
            run_calibration(pin)
        finally:
            pin.close()
