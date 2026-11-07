"""
Eternity Control Hub 2.0 — Pinpoint Telemetry & Gyro Calibration Tool.
======================================================================
Утилита вывода всех данных с модуля одометрии Pinpoint (ESP32-S3):
  - Угол гироскопа (Heading / Yaw) в формате REV Hub [-180..+180]°
  - Угловая скорость (Omega) в °/сек
  - Сырые тики одометров (Forward / Strafe)
  - Вычисленные координаты поля (X, Y в тиках)
  - Оценка дрейфа нуля гироскопа в реальном времени

Запуск:
  1) Напрямую через SSH терминал (без Driver Station):
     python3 programs/teleop_pinpoint_view.py
  2) Через Driver Station: выбрать teleop_pinpoint_view -> INIT -> START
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


def get_direction_label(heading_deg: float) -> str:
    """Текстовое пояснение текущего угла в стиле REV."""
    h = heading_deg
    if abs(h) < 10.0:
        return "Вперед [0°]"
    elif 80.0 <= h <= 100.0:
        return "Влево [+90°] (CCW)"
    elif -100.0 <= h <= -80.0:
        return "Вправо [-90°] (CW)"
    elif abs(h) >= 170.0:
        return "Назад [180°]"
    elif h > 0:
        return f"Влево вперед (+{h:.1f}°)"
    else:
        return f"Вправо вперед ({h:.1f}°)"


def run_telemetry_loop(pinpoint: Pinpoint, is_running_fn=lambda: True, rate_hz: float = 10.0):
    """Основной цикл вывода телеметрии в консоль."""
    if not pinpoint:
        print("[!] Ошибка: Модуль Pinpoint не подключен!")
        return

    interval = 1.0 / rate_hz
    start_time = time.time()
    initial_heading = pinpoint.get_heading()
    max_drift = 0.0

    print("\n" + "=" * 70)
    print("   🧭 PINPOINT TELEMETRY & GYRO CALIBRATION VIEWER (10 Hz)")
    print("=" * 70)
    print(" ПРАВИЛА REV HUB:")
    print("   • Поворот ВЛЕВО  (против часовой)  --> Угол РАСТЕТ со знаком [+]")
    print("   • Поворот ВПРАВО (по часовой)       --> Угол ПАДАЕТ со знаком [-]")
    print("   • Движение ВПЕРЕД                  --> Ticks Fwd РАСТУТ [+]")
    print("   • Движение ВЛЕВО                   --> Ticks Str изменяются")
    print("=" * 70 + "\n")

    iteration = 0
    while is_running_fn():
        iter_start = time.time()
        uptime = iter_start - start_time

        # Считываем данные одометрии и гироскопа
        x_ticks, y_ticks, heading = pinpoint.get_pose()
        ticks_fwd, ticks_str = pinpoint.get_ticks()
        vx, vy, omega = pinpoint.get_velocities()
        diag = pinpoint.get_diagnostics() if hasattr(pinpoint, "get_diagnostics") else {}

        # Расчет дрейфа нуля гироскопа (если робот неподвижен)
        drift = abs(heading - initial_heading)
        if drift > max_drift:
            max_drift = drift

        dir_label = get_direction_label(heading)
        pkts = diag.get("packets_received", 0)
        errs = diag.get("packets_corrupted", 0)

        # Форматированный вывод строки телеметрии
        conn_type = diag.get("connection_type", "I2C")
        log_line = (
            f"[{uptime:5.1f}s] "
            f"Heading: {heading:6.1f}° ({dir_label:18s}) | "
            f"Fwd Ticks: {ticks_fwd:7d} | "
            f"Str Ticks: {ticks_str:7d} | "
            f"X: {x_ticks:7.0f} | Y: {y_ticks:7.0f} | "
            f"Pkts: {pkts} (err={errs}) [{conn_type}]"
        )

        print(log_line)

        # Каждые 3 секунды выводим статус шины и дрейфа
        iteration += 1
        if iteration % (int(rate_hz) * 3) == 0:
            last_rx = diag.get("last_rx", [])
            rx_hex = " ".join(f"{b:02X}" for b in last_rx) if last_rx else "NONE"
            is_conn = diag.get("connected", False)

            if not is_conn or pkts == 0:
                print(f"  [!] ВНИМАНИЕ: Нет пакетов от ESP32! Канал: {conn_type}")
                print(f"      Последний сырой буфер: [{rx_hex}]")
                print("      -> Для I2C: проверьте SDA (RPi Pin 3 <-> ESP GPIO 8), SCL (RPi Pin 5 <-> ESP GPIO 9) и ОБЩУЮ ЗЕМЛЮ GND (RPi Pin 9)!")
                print("      -> Проверьте команду в консоли малинки: i2cdetect -y 1 (должен появиться адрес 31)")
            else:
                drift_rate = max_drift / max(1.0, uptime)
                status_text = "ОТЛИЧНО (стабилен)" if drift_rate < 0.05 else "ВНИМАНИЕ (дрейф)"
                print(f"  --> [Связь OK]: {conn_type} | Pkts={pkts} | Дрейф нуля: {max_drift:.2f}° ({status_text})")

        # Выдерживаем стабильную частоту опроса
        elapsed = time.time() - iter_start
        sleep_time = interval - elapsed
        if sleep_time > 0:
            time.sleep(sleep_time)


# ==============================================================================
# Опмод для запуска через Driver Station
# ==============================================================================

def init(robot: Robot):
    print("[PinpointView] Инициализация. Модуль готов к выводу данных.")
    if robot.pinpoint:
        robot.pinpoint.reset_pose(x=0.0, y=0.0, heading=0.0)
        time.sleep(0.1)


def go(robot: Robot):
    if robot.pinpoint:
        run_telemetry_loop(robot.pinpoint, is_running_fn=robot.is_running, rate_hz=10.0)
    else:
        print("[PinpointView] [!] Модуль Pinpoint не обнаружен в robot.pinpoint!")


# ==============================================================================
# Точка входа: автоматический выбор режима
# ==============================================================================

if __name__ == "__main__":
    # Если запуск выполнен через Driver Station / chn.py
    if os.environ.get("ETERNITY_MATCH_MODE") == "1":
        run_opmode(init, go)
    else:
        # Прямой запуск из терминала SSH / командной строки
        print("[PinpointView] Запуск в режиме прямого консольного монитора...")
        pin = Pinpoint()
        try:
            time.sleep(0.4)
            # Сброс позы в 0 при старте монитора
            pin.reset_pose(x=0.0, y=0.0, heading=0.0)
            run_telemetry_loop(pin, is_running_fn=lambda: True, rate_hz=10.0)
        except KeyboardInterrupt:
            print("\n[PinpointView] Просмотр остановлен пользователем (Ctrl+C).")
        finally:
            pin.close()
