"""
Eternity Control Hub 2.0 — Pinpoint I2C Receiver Driver.
======================================================
Драйвер приема и разбора бинарных пакетов телеметрии одометрии Pinpoint (ESP32-S3).

Поддерживаемые режимы работы:
  1. Режим Master (основной на Raspberry Pi 4B):
     - RPi 4B опрашивает ESP32-S3 (адрес 0x31 / 0x30) по шине /dev/i2c-1 через библиотеку smbus2.
  2. Режим Slave (на Raspberry Pi):
     - RPi слушает шину через BSC I2C Slave (библиотека pigpio).
  3. Режим Virtual / Emulation:
     - Для тестирования на ПК под Windows/Linux/macOS без физического подключения.

Формат бинарного пакета (Little-Endian):
  [0]:      0xAA (Header 1)
  [1]:      0x55 (Header 2)
  [2..5]:   int32_t ticks_forward (до +-2.1 млрд)
  [6..9]:   int32_t ticks_strafe  (до +-2.1 млрд)
  [10..13]: float   heading_deg   (угол MPU-6050 [-180..+180]°)
  [14..15]: int16_t gyro_rate_z   (угловая скорость в 0.1 град/с: 45.2 dps -> 452)
  [16]:     uint8_t status        (бит 0: MPU готов, бит 1: откалиброван)
  [17]:     uint8_t checksum      (XOR байтов со 2 по 15 включительно)
  [18]:     0xFE (Tail)
"""
from __future__ import annotations

import time
import math
import struct
import threading
import sys
from typing import Optional, Tuple, Dict, Any, Union

# Библиотека SMBus2 для режима Master
try:
    import smbus2
    HAS_SMBUS2 = True
except ImportError:
    try:
        import smbus  # type: ignore
        HAS_SMBUS2 = True
    except ImportError:
        HAS_SMBUS2 = False

# Библиотека pigpio для аппаратного режима Slave на Raspberry Pi
try:
    import pigpio  # type: ignore
    HAS_PIGPIO = True
except ImportError:
    HAS_PIGPIO = False


PACKET_HEADER1 = 0xAA
PACKET_HEADER2 = 0x55
PACKET_TAIL    = 0xFE

PACKET_SIZE_19 = 19
PACKET_SIZE_18 = 18

DEFAULT_I2C_ADDR = 0x31
DEFAULT_I2C_BUS  = 1


def calc_packet_checksum(data: Union[bytes, bytearray, list]) -> int:
    """Вычисляет контрольную сумму XOR байтов со 2 по 15 включительно."""
    if len(data) < 16:
        return 0
    cs = 0
    for b in data[2:16]:
        cs ^= b
    return cs


class PinpointI2CReceiver:
    """
    Универсальный класс приема и парсинга пакетов одометрии Pinpoint I2C.
    Поддерживает:
      - Режим I2C Master (через smbus2)
      - Режим I2C Slave (через pigpio BSC)
      - Виртуальный режим (эмуляция / инъекция пакетов для тестов)
      - Проверку заголовков 0xAA 0x55, хвоста 0xFE и чексуммы XOR
      - Предоставление методов: get_ticks(), get_heading(), get_gyro_rate(), get_status()
    """

    def __init__(
        self,
        i2c_addr: int = DEFAULT_I2C_ADDR,
        mode: str = "auto",  # "auto", "master", "slave", "virtual"
        i2c_bus: int = DEFAULT_I2C_BUS,
        poll_rate_hz: float = 100.0,
    ):
        self.i2c_addr = int(i2c_addr)
        self.requested_mode = mode.lower().strip()
        self.i2c_bus = int(i2c_bus)
        self.poll_interval = 1.0 / max(1.0, min(500.0, float(poll_rate_hz)))

        self._active_mode = "VIRTUAL"
        self._connected = False
        self._smbus = None
        self._pi = None

        self._lock = threading.RLock()
        self._running = False
        self._thread: Optional[threading.Thread] = None

        # Данные одометрии
        self._ticks_forward = 0
        self._ticks_strafe = 0
        self._heading_deg = 0.0
        self._gyro_rate_dps = 0.0
        self._status_byte = 0
        self._mpu_ready = False
        self._mpu_calibrated = False

        # Статистика пакетов
        self._packets_received = 0
        self._packets_corrupted = 0
        self._last_packet_time = 0.0
        self._last_raw_packet: list[int] = []

        # Буфер приема для потокового парсинга (в режиме slave)
        self._rx_stream_buffer = bytearray()

        self._init_backend()
        self._start_thread()

    def _init_backend(self) -> None:
        """Инициализация оборудования в зависимости от доступности и выбранного режима."""
        # 1. Режим Master (Raspberry Pi опрашивает ESP32)
        if self.requested_mode in ("auto", "master"):
            if HAS_SMBUS2 and sys.platform.startswith("linux"):
                try:
                    bus = smbus2.SMBus(self.i2c_bus)
                    self._smbus = bus
                    self._active_mode = "MASTER (smbus2)"
                    self._connected = True
                    print(f"[PinpointI2C] [OK] Режим I2C Master активен (/dev/i2c-{self.i2c_bus}, Slave Addr: 0x{self.i2c_addr:02X})")
                    return
                except Exception as e:
                    if self.requested_mode == "master":
                        print(f"[PinpointI2C] [!] Не удалось инициализировать SMBus Master: {e}")

        # 2. Режим Slave (Raspberry Pi как ведомый через pigpio BSC)
        if self.requested_mode in ("auto", "slave"):
            if HAS_PIGPIO and sys.platform.startswith("linux"):
                try:
                    pi = pigpio.pi()
                    if pi.connected:
                        # Настройка BSC как I2C Slave
                        pi.bsc_i2c(self.i2c_addr)
                        self._pi = pi
                        self._active_mode = "SLAVE (pigpio BSC)"
                        self._connected = True
                        print(f"[PinpointI2C] [OK] Режим I2C Slave активен (pigpio BSC Addr: 0x{self.i2c_addr:02X})")
                        return
                except Exception as e:
                    if self.requested_mode == "slave":
                        print(f"[PinpointI2C] [!] Не удалось инициализировать pigpio BSC Slave: {e}")

        # 3. Виртуальный режим (эмуляция)
        self._active_mode = "VIRTUAL / EMULATION"
        self._connected = False
        print(f"[PinpointI2C] [i] Запущен режим {self._active_mode}. Ожидание пакетов или feed_packet().")

    def _start_thread(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._worker_loop, daemon=True, name="PinpointI2CReceiver")
        self._thread.start()

    def _worker_loop(self) -> None:
        while self._running:
            try:
                if "MASTER" in self._active_mode and self._smbus:
                    self._poll_master_read()
                elif "SLAVE" in self._active_mode and self._pi:
                    self._poll_slave_read()
                else:
                    time.sleep(self.poll_interval)
            except Exception:
                time.sleep(self.poll_interval)

    def _poll_master_read(self) -> None:
        """Опрос в режиме Master через smbus2."""
        try:
            rx = None
            try:
                msg = smbus2.i2c_msg.read(self.i2c_addr, PACKET_SIZE_19)
                self._smbus.i2c_rdwr(msg)
                rx = list(msg)
            except Exception:
                try:
                    rx = self._smbus.read_i2c_block_data(self.i2c_addr, 0x00, PACKET_SIZE_19)
                except Exception:
                    pass

            if rx:
                self.parse_packet(bytes(rx))
            time.sleep(self.poll_interval)
        except Exception:
            time.sleep(self.poll_interval)

    def _poll_slave_read(self) -> None:
        """Чтение FIFO буфера в режиме Slave через pigpio BSC."""
        try:
            status, count, data = self._pi.bsc_i2c(self.i2c_addr)
            if count > 0 and data:
                with self._lock:
                    self._rx_stream_buffer.extend(data)
                self._process_stream_buffer()
            time.sleep(0.002)
        except Exception:
            time.sleep(0.005)

    def _process_stream_buffer(self) -> None:
        """Поиск и извлечение пакетов из потокового буфера в режиме Slave."""
        with self._lock:
            buf = self._rx_stream_buffer
            while len(buf) >= PACKET_SIZE_18:
                # Поиск преамбулы 0xAA 0x55
                idx = buf.find(b"\xAA\x55")
                if idx == -1:
                    if len(buf) > 0 and buf[-1] == PACKET_HEADER1:
                        del buf[:-1]
                    else:
                        buf.clear()
                    break

                if idx > 0:
                    del buf[:idx]

                if len(buf) < PACKET_SIZE_18:
                    break

                # Проверяем 19-байтный пакет
                if len(buf) >= PACKET_SIZE_19 and buf[18] == PACKET_TAIL:
                    candidate = bytes(buf[:PACKET_SIZE_19])
                    del buf[:PACKET_SIZE_19]
                    self._parse_validated_packet(candidate)
                    continue

                # Проверяем 18-байтный пакет
                if buf[17] == PACKET_TAIL:
                    candidate = bytes(buf[:PACKET_SIZE_18])
                    del buf[:PACKET_SIZE_18]
                    self._parse_validated_packet(candidate)
                    continue

                # Если хвост не совпал, сдвигаем на 1 байт и ищем дальше
                del buf[:1]

    def parse_packet(self, data: bytes) -> bool:
        """
        Проверяет и разбирает бинарный пакет Pinpoint.
        Возвращает True, если пакет корректен и обработан.
        """
        if not data or len(data) < PACKET_SIZE_18:
            with self._lock:
                self._packets_corrupted += 1
            return False

        # Проверка заголовков
        if data[0] != PACKET_HEADER1 or data[1] != PACKET_HEADER2:
            with self._lock:
                self._packets_corrupted += 1
            return False

        return self._parse_validated_packet(data)

    def _parse_validated_packet(self, data: bytes) -> bool:
        cs = calc_packet_checksum(data)

        # 1. Разбор 19-байтного пакета (с Tail 0xFE на индексе 18)
        if len(data) >= PACKET_SIZE_19 and data[18] == PACKET_TAIL:
            status_byte = data[16]
            pkt_cs = data[17]

            if cs != pkt_cs and (cs ^ status_byte) != pkt_cs:
                with self._lock:
                    self._packets_corrupted += 1
                return False

            ticks_fwd, ticks_str, heading_deg, gyro_raw = struct.unpack("<iifh", data[2:16])
            gyro_dps = float(gyro_raw) / 10.0

            self._update_state(ticks_fwd, ticks_str, heading_deg, gyro_dps, status_byte, data[:19])
            return True

        # 2. Разбор 18-байтного варианта
        elif len(data) >= PACKET_SIZE_18:
            if data[17] == PACKET_TAIL:
                # 18 байт с tail на конце: Header(2) + Data(14) + CS(1) + Tail(1)
                pkt_cs = data[16]
                if cs != pkt_cs:
                    with self._lock:
                        self._packets_corrupted += 1
                    return False
                ticks_fwd, ticks_str, heading_deg, gyro_raw = struct.unpack("<iifh", data[2:16])
                status_byte = 0x03
            else:
                # 18 байт без tail: Header(2) + Data(14) + Status(1) + CS(1)
                status_byte = data[16]
                pkt_cs = data[17]
                if cs != pkt_cs and (cs ^ status_byte) != pkt_cs:
                    with self._lock:
                        self._packets_corrupted += 1
                    return False
                ticks_fwd, ticks_str, heading_deg, gyro_raw = struct.unpack("<iifh", data[2:16])

            gyro_dps = float(gyro_raw) / 10.0
            self._update_state(ticks_fwd, ticks_str, heading_deg, gyro_dps, status_byte, data[:18])
            return True

        with self._lock:
            self._packets_corrupted += 1
        return False

    def _update_state(
        self,
        ticks_fwd: int,
        ticks_str: int,
        heading_deg: float,
        gyro_dps: float,
        status: int,
        raw_pkt: bytes,
    ) -> None:
        with self._lock:
            self._ticks_forward = ticks_fwd
            self._ticks_strafe = ticks_str
            self._heading_deg = heading_deg
            self._gyro_rate_dps = gyro_dps
            self._status_byte = status
            self._mpu_ready = bool(status & 0x01)
            self._mpu_calibrated = bool(status & 0x02)

            self._packets_received += 1
            self._last_packet_time = time.time()
            self._last_raw_packet = list(raw_pkt)
            self._connected = True

    def feed_packet(self, data: bytes) -> bool:
        """Инъекция пакета в драйвер (для unit-тестов и стендов)."""
        return self.parse_packet(data)

    # =========================================================================
    # Публичные методы получения данных
    # =========================================================================

    def get_ticks(self) -> Tuple[int, int]:
        """Возвращает текущие тики энкодеров (ticks_forward, ticks_strafe)."""
        with self._lock:
            return self._ticks_forward, self._ticks_strafe

    def get_heading(self) -> float:
        """Возвращает угол ориентации в градусах [-180..+180]°."""
        with self._lock:
            return self._heading_deg

    def get_gyro_rate(self) -> float:
        """Возвращает угловую скорость гироскопа Z в град/с (deg/s)."""
        with self._lock:
            return self._gyro_rate_dps

    def get_status(self) -> Dict[str, Any]:
        """Возвращает словарь состояния IMU."""
        with self._lock:
            return {
                "mpu_ready": self._mpu_ready,
                "calibrated": self._mpu_calibrated,
                "raw": self._status_byte,
            }

    def get_status_byte(self) -> int:
        """Сырой байт статуса датчика."""
        with self._lock:
            return self._status_byte

    def is_connected(self) -> bool:
        """Проверяет актуальность соединения."""
        with self._lock:
            if not self._connected:
                return False
            return (time.time() - self._last_packet_time) < 1.0

    def get_diagnostics(self) -> Dict[str, Any]:
        """Диагностическая сводка работы драйвера."""
        with self._lock:
            return {
                "connected": self.is_connected(),
                "active_mode": self._active_mode,
                "packets_received": self._packets_received,
                "packets_corrupted": self._packets_corrupted,
                "heading": self._heading_deg,
                "gyro_rate": self._gyro_rate_dps,
                "ticks": (self._ticks_forward, self._ticks_strafe),
                "status": self._status_byte,
                "last_raw": list(self._last_raw_packet),
            }

    def close(self) -> None:
        """Закрывает ресурсы шины I2C."""
        self._running = False
        if self._smbus is not None:
            try:
                self._smbus.close()
            except Exception:
                pass
            self._smbus = None

        if self._pi is not None:
            try:
                self._pi.bsc_i2c(0)  # отключение BSC slave
                self._pi.stop()
            except Exception:
                pass
            self._pi = None

        self._connected = False
