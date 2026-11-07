#!/usr/bin/env python3
"""
Быстрый тест I2C связи Raspberry Pi 4B <-> ESP32-S3 Pinpoint
================================================================
Запуск на Raspberry Pi:
    python3 pinpoint/test_i2c_rpi.py
"""

import sys
import os
import time
import struct

try:
    import smbus2
    HAS_SMBUS2 = True
except ImportError:
    try:
        import smbus  # type: ignore
        HAS_SMBUS2 = True
    except ImportError:
        HAS_SMBUS2 = False

I2C_BUS = 1
PINPOINT_ADDR = 0x31
PACKET_SIZE = 19
PACKET_HEADER1 = 0xAA
PACKET_HEADER2 = 0x55
PACKET_TAIL = 0xFE


def main():
    global PINPOINT_ADDR
    print("=" * 70)
    print(" 🚀 ЭКСПРЕСС-ТЕСТ I2C СВЯЗИ RASPBERRY PI 4B <-> ESP32-S3 PINPOINT")
    print("=" * 70)

    # 1. Проверка наличия шины I2C в системе
    if not os.path.exists(f"/dev/i2c-{I2C_BUS}"):
        print(f"\n[!] ОШИБКА: Устройство /dev/i2c-{I2C_BUS} не найдено!")
        print("    Включите I2C на Raspberry Pi:")
        print("    1) sudo raspi-config")
        print("    2) Interface Options -> I2C -> Enable -> Yes")
        print("    3) sudo reboot\n")
        sys.exit(1)

    if not HAS_SMBUS2:
        print("\n[!] ОШИБКА: Библиотека smbus2 не установлена!")
        print("    Установите её командой: sudo apt-get install -y python3-smbus python3-smbus2\n")
        sys.exit(1)

    bus = smbus2.SMBus(I2C_BUS)
    print(f"\n[OK] Шина /dev/i2c-{I2C_BUS} открыта.")

    # 2. Проверка адреса 0x31
    print(f"[...] Опрос ESP32-S3 по адресу 0x{PINPOINT_ADDR:02X}...")
    try:
        # Пробный запрос чтения 1 байта
        bus.read_byte(PINPOINT_ADDR)
        print(f"[OK] ESP32-S3 ответила на адресе 0x{PINPOINT_ADDR:02X}!")
    except Exception as e:
        # Попробуем альтернативный адрес 0x30
        try:
            bus.read_byte(0x30)
            print("[OK] ESP32-S3 обнаружена на альтернативном адресе 0x30!")
            PINPOINT_ADDR = 0x30
        except Exception:
            print(f"\n[!] ВНИМАНИЕ: ESP32-S3 не отвечает на адресе 0x{PINPOINT_ADDR:02X} (и 0x30).")
            print(f"    Причина: {e}")
            print("\n    ПРОВЕРЬТЕ ПОДКЛЮЧЕНИЕ:")
            print("    1. SDA: ESP32 GPIO 8  <---> Raspberry Pi Pin 3 (SDA)")
            print("    2. SCL: ESP32 GPIO 9  <---> Raspberry Pi Pin 5 (SCL)")
            print("    3. GND: ESP32 GND     <---> Raspberry Pi Pin 9 (GND) [ОБЯЗАТЕЛЬНО!]")
            print("    4. Питание: ESP32 горит ли светодиод питания?")
            print("\n    Проверьте шину командой: i2cdetect -y 1 (должен появиться адрес 31)\n")
            # Продолжим попытки в цикле на случай, если ESP32 еще стартует

    print("\nЗапуск непрерывного чтения пакетов (Ctrl+C для выхода)...")
    print("-" * 70)
    print(f"{'Время':8s} | {'Forward':10s} | {'Strafe':10s} | {'Heading':10s} | {'Rate':8s} | {'Status':8s} | {'Пакеты':8s}")
    print("-" * 70)

    pkts_ok = 0
    pkts_err = 0
    start_time = time.time()

    try:
        while True:
            t0 = time.time()
            try:
                # Читаем ровно 19 байт за один запрос
                msg = smbus2.i2c_msg.read(PINPOINT_ADDR, PACKET_SIZE)
                bus.i2c_rdwr(msg)
                raw = list(msg)

                # Проверка заголовков
                if len(raw) == PACKET_SIZE and raw[0] == PACKET_HEADER1 and raw[1] == PACKET_HEADER2 and raw[18] == PACKET_TAIL:
                    # Проверка контрольной суммы XOR
                    calc_cs = 0
                    for b in raw[2:16]:
                        calc_cs ^= b

                    if calc_cs == raw[17]:
                        # Распаковка полей
                        # <BB i i f h B B B
                        ticks_fwd, ticks_str, heading, rate_raw, status, cs, tail = struct.unpack(
                            "<ii fhBBB", bytes(raw[2:])
                        )
                        rate_dps = rate_raw / 10.0
                        pkts_ok += 1

                        st_str = "OK" if (status & 0x01) else "NO_MPU"
                        if status & 0x02:
                            st_str += "+CAL"

                        uptime = time.time() - start_time
                        print(
                            f"\r{uptime:6.1f}s  | {ticks_fwd:10d} | {ticks_str:10d} | {heading:9.2f}° | {rate_dps:7.1f}° | {st_str:8s} | OK={pkts_ok} (err={pkts_err})",
                            end="",
                            flush=True
                        )
                    else:
                        pkts_err += 1
                else:
                    pkts_err += 1

            except Exception:
                pkts_err += 1

            time.sleep(0.05)  # 20 Гц опрос для наглядности консоли

    except KeyboardInterrupt:
        print("\n\n" + "=" * 70)
        print("Тест завершен пользователем.")
        print(f"Успешно получено пакетов: {pkts_ok}")
        print(f"Ошибок / пропусков:        {pkts_err}")
        print("=" * 70)


if __name__ == "__main__":
    main()
