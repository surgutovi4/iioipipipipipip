"""
Eternity Control Hub 2.0 — Pinpoint Odometry Driver (I2C Master / SPI / Serial).
================================================================================
Raspberry Pi 4B выступает в роли I2C Master (шина /dev/i2c-1, пины GPIO 2 SDA / GPIO 3 SCL)
и опрашивает модуль ESP32-S3 Pinpoint (I2C Slave, адрес 0x31 или 0x30) строго по запросу (On-Request).

Передает:
  - Сырые тики двух квадратурных оптических одометров (forward, strafe) до +-2.1 млрд тиков
  - Угол ориентации гироскопа MPU-6050 в градусах [-180..+180]°
  - Мгновенную угловую скорость Z с гироскопа (в град/с)
  - Статус готовности и калибровки IMU (mpu_ready, calibrated)

Резервные каналы связи:
  - SPI Master (/dev/spidev0.1, CE1)
  - USB-Serial (для отладки на ПК)
  - Автономная эмуляция (при отсутствии физического оборудования)

Единицы измерения: тики, миллиметры (мм) и градусы (°).
Начало координат робота: (0, 0, 0°) при старте.
"""
from __future__ import annotations

import time
import math
import struct
import threading
import glob
import sys
from typing import Optional, Tuple, Union, Dict, Any

# Поддержка аппаратного I2C через smbus2 (Raspberry Pi 4B)
try:
    import smbus2
    HAS_SMBUS2 = True
except ImportError:
    try:
        import smbus  # type: ignore
        HAS_SMBUS2 = True
    except ImportError:
        HAS_SMBUS2 = False

# Поддержка аппаратного SPI через spidev
try:
    import spidev
    HAS_SPIDEV = True
except ImportError:
    HAS_SPIDEV = False

# Поддержка USB-Serial
try:
    import serial
    import serial.tools.list_ports
    HAS_SERIAL = True
except ImportError:
    HAS_SERIAL = False


# ===================== КОНСТАНТЫ И НАСТРОЙКИ ПО УМОЛЧАНИЮ =====================

# Настройки I2C по умолчанию для Raspberry Pi 4B
I2C_BUS_DEFAULT = 1            # /dev/i2c-1 (GPIO 2 SDA, GPIO 3 SCL)
I2C_ADDR_DEFAULT = 0x31        # Стандартный адрес GoBilda Pinpoint (поддерживается и 0x30)

# Настройки SPI по умолчанию
SPI_BUS_DEFAULT = 0
SPI_DEVICE_DEFAULT = 1         # CE1 (GPIO 7, Pin 26 на Raspberry Pi)
SPI_SPEED_HZ_DEFAULT = 100_000 # 100 кГц
SPI_MODE_DEFAULT = 0

# Бинарный протокол Pinpoint (Little-Endian):
# [0]:      0xAA (Header 1)
# [1]:      0x55 (Header 2)
# [2..5]:   int32_t ticks_forward (4 байта)
# [6..9]:   int32_t ticks_strafe  (4 байта)
# [10..13]: float   heading_deg   (4 байта)
# [14..15]: int16_t gyro_rate_z   (2 байта, в 0.1 град/с)
# [16]:     uint8_t status        (1 байт, бит 0: MPU готов, бит 1: откалиброван)
# [17]:     uint8_t checksum      (1 байт, XOR байтов 2..15)
# [18]:     0xFE (Tail)
PACKET_HEADER1 = 0xAA
PACKET_HEADER2 = 0x55
PACKET_TAIL    = 0xFE

PACKET_SIZE_I2C = 19           # Полный пакет I2C (18 байт данных/заголовков + Tail 0xFE)
PACKET_SIZE_18  = 18           # Вариант без Tail либо компактный
PACKET_SIZE_SPI = 16           # Наследуемый 16-байтный пакет SPI

# Калибровка одометров по умолчанию (тиков на мм)
# Стандартное колесо одометрии FTC (~48 мм диаметр, 600 PPR * 4 = 2400 тиков/об -> ~15.91 тиков/мм)
# GoBilda 4-bar pod: ~13.26291192 тиков/мм (336.88 тиков/дюйм)
DEFAULT_TICKS_PER_MM = 13.26291192


class Pinpoint:
    """
    Высокоскоростной драйвер одометрии Pinpoint для Raspberry Pi 4B.
    Поддерживает:
      - Аппаратный I2C Master (шина /dev/i2c-1, адрес 0x31 или 0x30) в режиме On-Request
      - Аппаратный SPI Master (шина 0, устройство CE1)
      - Резервное чтение через USB-Serial при тестировании с ПК
      - Автономную эмуляцию при отсутствии физического оборудования
      - Точный расчет кинематики двух одометров с компенсацией смещения (pod offsets)
      - Все координаты в тиках, миллиметрах (мм) и градусах (°)
    """

    def __init__(
        self,
        i2c_bus: int = I2C_BUS_DEFAULT,
        i2c_addr: int = I2C_ADDR_DEFAULT,
        spi_bus: int = SPI_BUS_DEFAULT,
        spi_device: int = SPI_DEVICE_DEFAULT,
        ticks_per_mm_forward: float = DEFAULT_TICKS_PER_MM,
        ticks_per_mm_strafe: float = DEFAULT_TICKS_PER_MM,
        x_pod_offset_mm: float = 0.0,
        y_pod_offset_mm: float = 0.0,
        port: Optional[str] = None,
        baudrate: int = 115200,
        invert_heading: bool = False,
        interface: str = "auto",  # "auto", "i2c", "spi", "serial", "emulation"
    ):
        self.i2c_bus = int(i2c_bus)
        self.i2c_addr = int(i2c_addr)
        self.spi_bus = int(spi_bus)
        self.spi_device = int(spi_device)
        self.ticks_per_mm_forward = float(ticks_per_mm_forward)
        self.ticks_per_mm_strafe = float(ticks_per_mm_strafe)
        self.x_pod_offset = float(x_pod_offset_mm)
        self.y_pod_offset = float(y_pod_offset_mm)
        self.forward_direction = 1
        self.strafe_direction = 1
        self.invert_heading = bool(invert_heading)
        self.interface = interface.lower().strip()

        # Аппаратные дескрипторы
        self._smbus = None
        self._spi = None
        self._ser = None

        self._using_i2c = False
        self._using_spi = False
        self._connected = False
        self._connection_type = "EMULATION"

        self._packets_received = 0
        self._packets_corrupted = 0
        self._last_raw_rx: list[int] = []

        self._lock = threading.RLock()

        # Абсолютные координаты поля (в ТИКАХ и угол в градусах REV [-180..+180]°)
        self._x = 0.0
        self._y = 0.0
        self._heading = 0.0

        # Скорости (тиков/с и град/с)
        self._vx = 0.0
        self._vy = 0.0
        self._omega = 0.0

        # Сырые данные с ESP32
        self._raw_ticks_forward = 0
        self._raw_ticks_strafe = 0
        self._raw_heading_deg = 0.0
        self._raw_gyro_rate_dps = 0.0
        self._status_byte = 0
        self._mpu_ready = False
        self._mpu_calibrated = False

        # Предыдущие значения для дифференциальной одометрии
        self._prev_ticks_fwd = 0
        self._prev_ticks_str = 0
        self._prev_heading_deg = 0.0
        self._first_read = True

        self._last_update_time = 0.0
        self._running = False
        self._thread: Optional[threading.Thread] = None

        # Инициализация подключения
        self._init_connection(port, baudrate)

        # Запуск фонового потока опроса (100–200 Гц)
        self._start_thread()

    def _init_connection(self, serial_port: Optional[str], baudrate: int) -> None:
        """Попытка подключения в порядке приоритета: I2C Master -> SPI Master -> USB-Serial -> Эмуляция."""

        # 1. Попытка I2C Master (основной режим для Raspberry Pi 4B)
        if self.interface in ("auto", "i2c"):
            if HAS_SMBUS2 and sys.platform.startswith("linux"):
                try:
                    bus = smbus2.SMBus(self.i2c_bus)
                    # Проверочный опрос наличия ведомого на адресе i2c_addr
                    try:
                        # Читаем 1 байт или опрашиваем i2c_msg
                        msg = smbus2.i2c_msg.read(self.i2c_addr, 1)
                        bus.i2c_rdwr(msg)
                    except Exception:
                        pass  # Не критично при инициализации, модуль может отвечать только на полный пакет

                    self._smbus = bus
                    self._using_i2c = True
                    self._connected = True
                    self._connection_type = f"I2C Master (/dev/i2c-{self.i2c_bus}, Addr: 0x{self.i2c_addr:02X})"
                    print(f"[Pinpoint] [OK] Подключено по I2C Master: /dev/i2c-{self.i2c_bus} (ESP32 Slave 0x{self.i2c_addr:02X})")
                    return
                except Exception as e:
                    if self.interface == "i2c":
                        print(f"[Pinpoint] [!] Ошибка открытия I2C шины {self.i2c_bus}: {e}")

        # 2. Попытка SPI Master (резервный аппаратный режим)
        if self.interface in ("auto", "spi"):
            if HAS_SPIDEV and sys.platform.startswith("linux"):
                try:
                    spi = spidev.SpiDev()
                    spi.open(self.spi_bus, self.spi_device)
                    spi.max_speed_hz = SPI_SPEED_HZ_DEFAULT
                    spi.mode = SPI_MODE_DEFAULT
                    self._spi = spi
                    self._using_spi = True
                    self._connected = True
                    self._connection_type = f"SPI (/dev/spidev{self.spi_bus}.{self.spi_device})"
                    print(f"[Pinpoint] [OK] Подключено по SPI Master: /dev/spidev{self.spi_bus}.{self.spi_device}")
                    return
                except Exception as e:
                    if self.interface == "spi":
                        print(f"[Pinpoint] [!] SPI недоступен: {e}")

        # 3. Попытка USB-Serial (только если порт явно указан или выбран режим serial)
        if (self.interface == "serial" or (self.interface == "auto" and serial_port)) and HAS_SERIAL:
            port_to_try = serial_port
            if not port_to_try and HAS_SERIAL:
                try:
                    ports = [p.device for p in serial.tools.list_ports.comports()]
                    if ports:
                        port_to_try = ports[0]
                except Exception:
                    pass

            if port_to_try:
                try:
                    ser = serial.Serial(port_to_try, baudrate, timeout=0.05)
                    self._ser = ser
                    self._connected = True
                    self._connection_type = f"SERIAL ({port_to_try})"
                    print(f"[Pinpoint] [OK] Подключено по Serial: {port_to_try} ({baudrate} baud)")
                    return
                except Exception as e:
                    if self.interface == "serial":
                        print(f"[Pinpoint] [!] Serial недоступен: {e}")

        # 4. Режим автономной эмуляции
        self._connection_type = "EMULATION (НЕТ СВЯЗИ С ЖЕЛЕЗОМ)"
        self._connected = False
        print("[Pinpoint] [!] Аппаратный модуль Pinpoint не обнаружен. Одометрия работает в режиме эмуляции (старт в 0, 0, 0°).")

    def _start_thread(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._reader_loop, daemon=True, name="PinpointReader")
        self._thread.start()

    def _reader_loop(self) -> None:
        while self._running:
            try:
                if self._using_i2c and self._smbus:
                    self._read_i2c_packet()
                elif self._using_spi and self._spi:
                    self._read_spi_packet()
                elif self._ser and self._ser.is_open:
                    self._read_serial_stream()
                else:
                    time.sleep(0.02)
            except Exception:
                time.sleep(0.02)

    # =========================================================================
    # Чтение пакетов I2C Master (On-Request Polling)
    # =========================================================================

    def _read_i2c_packet(self) -> bool:
        """Опрашивает ESP32-S3 по шине I2C и декодирует 18/19-байтный пакет одометрии."""
        try:
            rx = None
            # 1. Попытка чистого I2C-чтения (i2c_msg)
            try:
                msg = smbus2.i2c_msg.read(self.i2c_addr, PACKET_SIZE_I2C)
                self._smbus.i2c_rdwr(msg)
                rx = list(msg)
            except Exception:
                # 2. Резерв через SMBus block read
                try:
                    rx = self._smbus.read_i2c_block_data(self.i2c_addr, 0x00, PACKET_SIZE_I2C)
                except Exception:
                    pass

            if not rx or len(rx) < 16:
                self._packets_corrupted += 1
                time.sleep(0.005)
                return False

            self._last_raw_rx = list(rx)

            # Проверка сигнатуры заголовка 0xAA 0x55
            if rx[0] != PACKET_HEADER1 or rx[1] != PACKET_HEADER2:
                self._packets_corrupted += 1
                time.sleep(0.005)
                return False

            # Вариант А: Полный 19-байтный пакет (с Tail 0xFE на индексе 18)
            if len(rx) >= 19 and rx[18] == PACKET_TAIL:
                # Контрольная сумма XOR по байтам 2..15
                cs = 0
                for b in rx[2:16]:
                    cs ^= b

                pkt_cs = rx[17]
                status_byte = rx[16]

                # Проверка контрольной суммы (с поддержкой включения status)
                if cs != pkt_cs and (cs ^ status_byte) != pkt_cs:
                    self._packets_corrupted += 1
                    time.sleep(0.002)
                    return False

                ticks_fwd, ticks_str, heading_deg, gyro_rate_raw = struct.unpack("<iifh", bytes(rx[2:16]))
                gyro_dps = float(gyro_rate_raw) / 10.0

                self._packets_received += 1
                self._process_new_raw_data(ticks_fwd, ticks_str, heading_deg, gyro_dps, status_byte)
                time.sleep(0.005)  # 100-200 Гц опрос
                return True

            # Вариант Б: 18-байтный пакет
            elif len(rx) >= 18:
                cs = 0
                for b in rx[2:16]:
                    cs ^= b

                if rx[17] == PACKET_TAIL:
                    # Хвост 0xFE на 17 байте, контрольная сумма на 16 байте
                    if cs != rx[16]:
                        self._packets_corrupted += 1
                        time.sleep(0.002)
                        return False
                    ticks_fwd, ticks_str, heading_deg, gyro_raw = struct.unpack("<iifh", bytes(rx[2:16]))
                    st = 0x03
                else:
                    # Статус на 16 байте, чексумма на 17 байте
                    st = rx[16]
                    pkt_cs = rx[17]
                    if cs != pkt_cs and (cs ^ st) != pkt_cs:
                        self._packets_corrupted += 1
                        time.sleep(0.002)
                        return False
                    ticks_fwd, ticks_str, heading_deg, gyro_raw = struct.unpack("<iifh", bytes(rx[2:16]))

                gyro_dps = float(gyro_raw) / 10.0
                self._packets_received += 1
                self._process_new_raw_data(ticks_fwd, ticks_str, heading_deg, gyro_dps, st)
                time.sleep(0.005)
                return True

            self._packets_corrupted += 1
            time.sleep(0.005)
            return False

        except Exception:
            self._packets_corrupted += 1
            time.sleep(0.01)
            return False

    # =========================================================================
    # Резервное чтение пакетов SPI Master (16 байт)
    # =========================================================================

    def _read_spi_packet(self) -> bool:
        """Считывает 16-байтный пакет по шине SPI (CE1)."""
        try:
            tx = [0x00] * PACKET_SIZE_SPI
            rx = self._spi.xfer2(tx)
            self._last_raw_rx = list(rx) if rx else []
            if len(rx) < PACKET_SIZE_SPI:
                self._packets_corrupted += 1
                return False

            if rx[0] != PACKET_HEADER1 or rx[1] != PACKET_HEADER2 or rx[15] != PACKET_TAIL:
                self._packets_corrupted += 1
                time.sleep(0.005)
                return False

            cs = 0
            for b in rx[2:14]:
                cs ^= b
            if cs != rx[14]:
                self._packets_corrupted += 1
                time.sleep(0.002)
                return False

            ticks_fwd, ticks_str, heading_deg = struct.unpack("<iif", bytes(rx[2:14]))
            self._packets_received += 1
            self._process_new_raw_data(ticks_fwd, ticks_str, heading_deg, 0.0, 0x03)
            time.sleep(0.005)
            return True

        except Exception:
            self._packets_corrupted += 1
            time.sleep(0.01)
            return False

    # =========================================================================
    # Резервное чтение Serial
    # =========================================================================

    def _read_serial_stream(self) -> None:
        """Разбор потока данных из USB-Serial."""
        try:
            if not self._ser or not self._ser.is_open:
                time.sleep(0.02)
                return
            if getattr(self._ser, "in_waiting", 0) == 0:
                time.sleep(0.01)
                return
            line = self._ser.readline().decode("utf-8", errors="ignore").strip()
            if not line:
                return

            import re
            m_fwd = re.search(r"Fwd:\s*([-\d]+)", line)
            m_str = re.search(r"Str:\s*([-\d]+)", line)
            m_h   = re.search(r"H:\s*([-\d.]+)", line)
            m_r   = re.search(r"Rate:\s*([-\d.]+)", line)

            if m_fwd and m_str and m_h:
                tf = int(m_fwd.group(1))
                ts = int(m_str.group(1))
                hd = float(m_h.group(1))
                rate = float(m_r.group(1)) if m_r else 0.0
                self._process_new_raw_data(tf, ts, hd, rate, 0x03)
        except Exception:
            time.sleep(0.01)

    # =========================================================================
    # Высокоточный расчет одометрии и кинематики
    # =========================================================================

    def _process_new_raw_data(
        self,
        raw_ticks_fwd: int,
        raw_ticks_str: int,
        raw_heading_deg: float,
        gyro_rate_dps: float = 0.0,
        status: int = 0x03,
    ) -> None:
        """
        Вычисляет одометрию:
          - Координаты X и Y в ТИКАХ энкодеров с компенсацией смещения осей подов
          - Угол Heading в стандарте REV Hub: [-180.0, +180.0] градусов (+ влево/CCW, - вправо/CW)
          - Мгновенные скорости robot pose
        """
        now = time.time()
        with self._lock:
            dt = max(1e-4, now - self._last_update_time) if self._last_update_time > 0 else 0.01

            tf = raw_ticks_fwd * self.forward_direction
            ts = raw_ticks_str * self.strafe_direction

            raw_h = -raw_heading_deg if self.invert_heading else raw_heading_deg
            hd = (raw_h + 180.0) % 360.0 - 180.0

            self._raw_ticks_forward = raw_ticks_fwd
            self._raw_ticks_strafe = raw_ticks_str
            self._raw_heading_deg = raw_heading_deg
            self._raw_gyro_rate_dps = gyro_rate_dps
            self._status_byte = status
            self._mpu_ready = bool(status & 0x01)
            self._mpu_calibrated = bool(status & 0x02)

            if self._first_read:
                self._prev_ticks_fwd = tf
                self._prev_ticks_str = ts
                self._prev_heading_deg = hd
                self._heading = hd
                self._first_read = False
                self._last_update_time = now
                return

            d_ticks_fwd = tf - self._prev_ticks_fwd
            d_ticks_str = ts - self._prev_ticks_str

            # Разница угла в градусах со знаком [-180, 180)
            d_heading_deg = (hd - self._prev_heading_deg + 180.0) % 360.0 - 180.0
            d_heading_rad = math.radians(d_heading_deg)

            # Перемещение в тиках с учетом смещения осей одометров
            d_fwd_trans = float(d_ticks_fwd) - self.y_pod_offset * d_heading_rad
            d_str_trans = float(d_ticks_str) + self.x_pod_offset * d_heading_rad

            # Средний угол робота за шаг времени
            avg_h_deg = (self._prev_heading_deg + d_heading_deg * 0.5 + 180.0) % 360.0 - 180.0
            avg_heading_rad = math.radians(avg_h_deg)

            cos_h = math.cos(avg_heading_rad)
            sin_h = math.sin(avg_heading_rad)

            dx = d_fwd_trans * cos_h - d_str_trans * sin_h
            dy = d_fwd_trans * sin_h + d_str_trans * cos_h

            self._x += dx
            self._y += dy
            self._heading = hd

            self._vx = dx / dt
            self._vy = dy / dt
            self._omega = d_heading_deg / dt

            self._prev_ticks_fwd = tf
            self._prev_ticks_str = ts
            self._prev_heading_deg = hd
            self._last_update_time = now

    # =========================================================================
    # Публичный интерфейс управления и получения данных
    # =========================================================================

    def get_ticks(self) -> Tuple[int, int]:
        """Возвращает текущие тики энкодеров (forward_ticks, strafe_ticks)."""
        with self._lock:
            return (
                int(self._raw_ticks_forward * self.forward_direction),
                int(self._raw_ticks_strafe * self.strafe_direction),
            )

    def get_forward_ticks(self) -> int:
        """Текущие тики продольного одометра."""
        with self._lock:
            return int(self._raw_ticks_forward * self.forward_direction)

    def get_strafe_ticks(self) -> int:
        """Текущие тики поперечного одометра."""
        with self._lock:
            return int(self._raw_ticks_strafe * self.strafe_direction)

    def get_heading(self) -> float:
        """Текущий угол ориентации робота в градусах в стандарте REV Hub: [-180.0, +180.0]°."""
        with self._lock:
            return self._heading

    def get_heading_deg(self) -> float:
        """Псевдоним get_heading() — угол в градусах [-180.0, +180.0]°."""
        return self.get_heading()

    def get_heading_rad(self) -> float:
        """Угол ориентации робота в радианах [-pi, +pi]."""
        with self._lock:
            return math.radians(self._heading)

    def get_heading_360(self) -> float:
        """Угол ориентации робота в диапазоне [0, 360) градусов."""
        with self._lock:
            return (self._heading + 360.0) % 360.0

    def get_yaw(self) -> float:
        """Рыскание (Yaw) в стандарте REV Hub: [-180.0, +180.0]°."""
        return self.get_heading()

    def get_gyro_rate(self) -> float:
        """Мгновенная угловая скорость Z с гироскопа в град/с (deg/s)."""
        with self._lock:
            return self._raw_gyro_rate_dps

    def get_status(self) -> Dict[str, Any]:
        """Возвращает словарь со статусом IMU датчика."""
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

    def get_pose(self) -> Tuple[float, float, float]:
        """Возвращает текущую позу (X в тиках, Y в тиках, Heading в градусах [-180..+180]°)."""
        with self._lock:
            return self._x, self._y, self._heading

    def get_x(self) -> float:
        """Координата X в тиках."""
        with self._lock:
            return self._x

    def get_y(self) -> float:
        """Координата Y в тиках."""
        with self._lock:
            return self._y

    def get_x_mm(self) -> float:
        """Координата X в миллиметрах."""
        with self._lock:
            return self._x / max(1e-6, self.ticks_per_mm_forward)

    def get_y_mm(self) -> float:
        """Координата Y в миллиметрах."""
        with self._lock:
            return self._y / max(1e-6, self.ticks_per_mm_strafe)

    def get_pose_mm(self) -> Tuple[float, float, float]:
        """Возвращает (X в мм, Y в мм, Heading в градусах [-180..+180]°)."""
        return self.get_x_mm(), self.get_y_mm(), self.get_heading()

    def get_velocities(self) -> Tuple[float, float, float]:
        """Возвращает скорости (vx_ticks_s, vy_ticks_s, omega_deg_s)."""
        with self._lock:
            return self._vx, self._vy, self._omega

    def set_invert_heading(self, invert: bool = True) -> None:
        """Инвертирует знак угла гироскопа."""
        with self._lock:
            self.invert_heading = bool(invert)

    def set_ticks_per_mm(self, forward: float, strafe: Optional[float] = None) -> None:
        """Устанавливает коэффициенты тиков на мм."""
        with self._lock:
            self.ticks_per_mm_forward = float(forward)
            self.ticks_per_mm_strafe = float(strafe) if strafe is not None else float(forward)

    def set_pod_offsets(self, x_offset_mm: float, y_offset_mm: float) -> None:
        """Устанавливает смещение осей одометров от центра вращения робота."""
        with self._lock:
            self.x_pod_offset = float(x_offset_mm)
            self.y_pod_offset = float(y_offset_mm)

    def reset_pose(self, x: float = 0.0, y: float = 0.0, heading: float = 0.0) -> None:
        """Сбрасывает текущую позу робота (по умолчанию в 0, 0, 0.0°)."""
        with self._lock:
            self._x = float(x)
            self._y = float(y)
            self._heading = (float(heading) + 180.0) % 360.0 - 180.0
            self._first_read = True

        # Отправка команды сброса на ESP32-S3
        if self._using_i2c and self._smbus:
            try:
                # Отправка командного байта 'R' (0x52)
                self._smbus.write_byte(self.i2c_addr, ord('R'))
            except Exception:
                pass
        elif self._using_spi and self._spi:
            try:
                reset_cmd = [ord("R")] + [0x00] * (PACKET_SIZE_SPI - 1)
                self._spi.xfer2(reset_cmd)
            except Exception:
                pass
        elif self._ser and self._ser.is_open:
            try:
                cmd = f"RESET:{x:.2f},{y:.2f},{heading:.2f}\n"
                self._ser.write(cmd.encode("utf-8"))
                self._ser.flush()
            except Exception:
                pass

        print(f"[Pinpoint] Поза сброшена: X={x:.1f} тиков, Y={y:.1f} тиков, Heading={heading:.1f}°")

    def is_connected(self) -> bool:
        """Проверяет статус подключения и актуальность пакетов."""
        if not self._connected:
            return False
        return (time.time() - self._last_update_time) < 1.0 if self._last_update_time > 0 else True

    def get_diagnostics(self) -> Dict[str, Any]:
        """Диагностическая сводка состояния шины, пакетов и IMU."""
        with self._lock:
            return {
                "connected": self.is_connected(),
                "connection_type": self._connection_type,
                "using_i2c": self._using_i2c,
                "using_spi": self._using_spi,
                "packets_received": self._packets_received,
                "packets_corrupted": self._packets_corrupted,
                "mpu_ready": self._mpu_ready,
                "mpu_calibrated": self._mpu_calibrated,
                "gyro_rate_dps": self._raw_gyro_rate_dps,
                "last_rx": list(self._last_raw_rx),
            }

    def update(self) -> None:
        """Метод ручного обновления (совместимость с PedroLib Localizer)."""
        pass

    # =========================================================================
    # Методы совместимости с Java PedroPathing PinpointDriver API
    # =========================================================================

    def setOffsets(self, x: float, y: float, units: str = "MM") -> None:
        scale = 25.4 if "INCH" in str(units).upper() else 1.0
        self.set_pod_offsets(x * scale, y * scale)

    def setEncoderResolution(self, ticks_per_unit: Union[float, str], units: Optional[str] = "MM") -> None:
        if isinstance(ticks_per_unit, str):
            tpm = 13.26291192 if "4_BAR" in ticks_per_unit else DEFAULT_TICKS_PER_MM
            self.set_ticks_per_mm(tpm, tpm)
        else:
            scale = 1.0 / 25.4 if units and "INCH" in str(units).upper() else 1.0
            tpm = float(ticks_per_unit) * scale
            self.set_ticks_per_mm(tpm, tpm)

    def setEncoderDirections(self, x_dir: int, y_dir: int) -> None:
        with self._lock:
            self.forward_direction = 1 if x_dir >= 0 else -1
            self.strafe_direction = 1 if y_dir >= 0 else -1

    def getPosX(self, units: str = "MM") -> float:
        x = self.get_x()
        return x / 25.4 if "INCH" in str(units).upper() else x

    def getPosY(self, units: str = "MM") -> float:
        y = self.get_y()
        return y / 25.4 if "INCH" in str(units).upper() else y

    def getHeading(self, units: str = "DEGREES") -> float:
        h = self.get_heading()
        return math.radians(h) if "RAD" in str(units).upper() else h

    def getHeadingVelocity(self, units: str = "DEGREES") -> float:
        with self._lock:
            om = self._omega
        return math.radians(om) if "RAD" in str(units).upper() else om

    def getVelX(self, units: str = "MM") -> float:
        with self._lock:
            vx = self._vx
        return vx / 25.4 if "INCH" in str(units).upper() else vx

    def getVelY(self, units: str = "MM") -> float:
        with self._lock:
            vy = self._vy
        return vy / 25.4 if "INCH" in str(units).upper() else vy

    def close(self) -> None:
        self._running = False
        if self._smbus is not None:
            try:
                self._smbus.close()
            except Exception:
                pass
            self._smbus = None
        if self._spi is not None:
            try:
                self._spi.close()
            except Exception:
                pass
            self._spi = None
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None
        self._connected = False
