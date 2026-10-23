"""
Eternity Control Hub 2.0 — Pinpoint Odometry Driver (SPI Master).
Raspberry Pi (Master) опрашивает модуль ESP32-S3 Pinpoint (Slave) по шине SPI (CE1 /dev/spidev0.1).
Передает сырые тики двух одометров (forward, strafe) и угол гироскопа IMU в градусах.
Расчет координат поля (X, Y в мм) и фильтрация производятся на Raspberry Pi.

Единицы измерения: миллиметры (мм) и градусы (°).
Начало координат робота: (0, 0, 0°) при старте.
"""
from __future__ import annotations

import time
import math
import struct
import threading
import glob
import sys
from typing import Optional, Tuple, Union

try:
    import spidev
    HAS_SPIDEV = True
except ImportError:
    HAS_SPIDEV = False

try:
    import serial
    import serial.tools.list_ports
    HAS_SERIAL = True
except ImportError:
    HAS_SERIAL = False

# Настройки SPI по умолчанию
SPI_BUS = 0
SPI_DEVICE = 1          # CE1 (GPIO 7, Pin 26 на Raspberry Pi)
SPI_SPEED_HZ = 500_000  # 500 кГц
SPI_MODE = 0            # Mode 0 (CPOL=0, CPHA=0)

# Протокол пакета ESP32 Pinpoint (16 байт Little-Endian):
# [0]: 0xAA
# [1]: 0x55
# [2..5]:   int32_t ticks_forward
# [6..9]:   int32_t ticks_strafe
# [10..13]: float   heading_deg
# [14]:     uint8_t checksum (XOR по байтам 2..13)
# [15]:     0xFE
PACKET_HEADER1 = 0xAA
PACKET_HEADER2 = 0x55
PACKET_TAIL    = 0xFE
PACKET_FORMAT  = "<BB i i f B B"
PACKET_SIZE    = 16

# Калибровка одометров по умолчанию (тиков на мм)
# Стандартное колесо одометрии FTC (~48 мм диаметр, 600 PPR * 4 = 2400 тиков/об -> ~15.91 тиков/мм)
# GoBilda 4-bar pod: ~13.26291192 тиков/мм (или 336.88 тиков/дюйм)
DEFAULT_TICKS_PER_MM = 13.26291192


class Pinpoint:
    """
    Высокоскоростной драйвер одометрии Pinpoint для Raspberry Pi.
    Поддерживает:
      - Аппаратный SPI Master (шина 0, устройство CE1)
      - Резервное чтение через USB-Serial при тестировании с ПК
      - Автономную эмуляцию при отсутствии физического оборудования
      - Точный расчет кинематики двух одометров с компенсацией смещения (pod offsets)
      - Все координаты в миллиметрах (мм) и градусах (°)
    """

    def __init__(
        self,
        spi_bus: int = SPI_BUS,
        spi_device: int = SPI_DEVICE,
        ticks_per_mm_forward: float = DEFAULT_TICKS_PER_MM,
        ticks_per_mm_strafe: float = DEFAULT_TICKS_PER_MM,
        x_pod_offset_mm: float = 0.0,
        y_pod_offset_mm: float = 0.0,
        port: Optional[str] = None,
        baudrate: int = 115200,
    ):
        self.spi_bus = spi_bus
        self.spi_device = spi_device
        self.ticks_per_mm_forward = float(ticks_per_mm_forward)
        self.ticks_per_mm_strafe = float(ticks_per_mm_strafe)
        self.x_pod_offset = float(x_pod_offset_mm)
        self.y_pod_offset = float(y_pod_offset_mm)
        self.forward_direction = 1
        self.strafe_direction = 1

        self._spi = None
        self._ser = None
        self._using_spi = False
        self._connected = False

        self._lock = threading.Lock()

        # Абсолютные координаты поля (мм, мм, градусы)
        self._x = 0.0
        self._y = 0.0
        self._heading = 0.0

        # Скорости (мм/с и град/с)
        self._vx = 0.0
        self._vy = 0.0
        self._omega = 0.0

        # Сырые тики и угол с ESP32
        self._raw_ticks_forward = 0
        self._raw_ticks_strafe = 0
        self._raw_heading_deg = 0.0

        # Предыдущие значения для дифференциальной одометрии
        self._prev_ticks_fwd = 0
        self._prev_ticks_str = 0
        self._prev_heading_deg = 0.0
        self._first_read = True

        self._last_update_time = time.time()
        self._running = False
        self._thread: Optional[threading.Thread] = None

        # Инициализация подключения
        self._init_connection(port, baudrate)

        # Запуск фонового потока опроса (100–200 Гц)
        self._start_thread()

    def _init_connection(self, serial_port: Optional[str], baudrate: int) -> None:
        """Попытка подключения: сначала SPI (Master), затем USB-Serial."""
        # 1. Попытка SPI Master
        if HAS_SPIDEV and sys.platform.startswith("linux"):
            try:
                spi = spidev.SpiDev()
                spi.open(self.spi_bus, self.spi_device)
                spi.max_speed_hz = SPI_SPEED_HZ
                spi.mode = SPI_MODE
                self._spi = spi
                self._using_spi = True
                self._connected = True
                print(f"[Pinpoint] [OK] Подключено по SPI Master: /dev/spidev{self.spi_bus}.{self.spi_device} ({SPI_SPEED_HZ // 1000} kHz)")
                return
            except Exception as e:
                print(f"[Pinpoint] [i] SPI /dev/spidev{self.spi_bus}.{self.spi_device} недоступен ({e}).")

        # 2. Попытка USB-Serial (только если port явно указан для отладки)
        if HAS_SERIAL and serial_port:
            try:
                ser = serial.Serial(serial_port, baudrate, timeout=0.05)
                self._ser = ser
                self._using_spi = False
                self._connected = True
                print(f"[Pinpoint] [OK] Подключено к ESP32 через Serial: {serial_port} ({baudrate} baud)")
                return
            except (OSError, serial.SerialException) as e:
                print(f"[Pinpoint] [i] Порт {serial_port} недоступен: {e}")

        print("[Pinpoint] [!] Аппаратный модуль Pinpoint не обнаружен. Одометрия работает в режиме эмуляции (старт в 0, 0, 0°).")
        self._connected = False

    def _start_thread(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._reader_loop, daemon=True, name="PinpointReader")
        self._thread.start()

    def _reader_loop(self) -> None:
        while self._running:
            try:
                if self._using_spi and self._spi:
                    self._read_spi_packet()
                elif self._ser and self._ser.is_open:
                    self._read_serial_stream()
                else:
                    time.sleep(0.02)
            except Exception as e:
                time.sleep(0.02)

    def _read_spi_packet(self) -> bool:
        """Передает и считывает 16-байтный пакет по SPI."""
        try:
            # Запрос данных (мастер шлет 16 нулевых байт или NOP)
            tx = [0x00] * PACKET_SIZE
            rx = self._spi.xfer2(tx)
            if len(rx) < PACKET_SIZE:
                return False

            # Проверка заголовков
            if rx[0] != PACKET_HEADER1 or rx[1] != PACKET_HEADER2 or rx[15] != PACKET_TAIL:
                time.sleep(0.005)
                return False

            # Проверка контрольной суммы XOR по байтам 2..13
            cs = 0
            for b in rx[2:14]:
                cs ^= b
            if cs != rx[14]:
                time.sleep(0.002)
                return False

            # Распаковка данных (Little-Endian: int32, int32, float)
            ticks_fwd, ticks_str, heading_deg = struct.unpack("<iif", bytes(rx[2:14]))

            self._process_new_raw_data(ticks_fwd, ticks_str, heading_deg)
            time.sleep(0.005)  # ~200 Гц опрос
            return True

        except Exception:
            time.sleep(0.01)
            return False

    def _read_serial_stream(self) -> None:
        """Чтение текстовых или бинарных пакетов от Serial."""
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

            # Формат ESP32: "X: 123.45 Y: 0.00 H: 45.00 | Ticks Fwd: 1000 Str: 500"
            import re
            m_fwd = re.search(r"Fwd:\s*([-\d]+)", line)
            m_str = re.search(r"Str:\s*([-\d]+)", line)
            m_h = re.search(r"H:\s*([-\d.]+)", line)

            if m_fwd and m_str and m_h:
                tf = int(m_fwd.group(1))
                ts = int(m_str.group(1))
                hd = float(m_h.group(1))
                self._process_new_raw_data(tf, ts, hd)
            else:
                # Альтернативный формат координат "X: ... Y: ... H: ..."
                mx = re.search(r"X:\s*([-\d.]+)", line)
                my = re.search(r"Y:\s*([-\d.]+)", line)
                if mx and my and m_h:
                    x = float(mx.group(1))
                    y = float(my.group(1))
                    h = float(m_h.group(1))
                    with self._lock:
                        self._x = x
                        self._y = y
                        self._heading = h
                        self._last_update_time = time.time()
        except Exception:
            time.sleep(0.01)

    def _process_new_raw_data(self, raw_ticks_fwd: int, raw_ticks_str: int, raw_heading_deg: float) -> None:
        """Вычисляет полевую одометрию (X, Y в мм) с учетом направления и смещения осей."""
        now = time.time()
        with self._lock:
            dt = max(1e-4, now - self._last_update_time)

            tf = raw_ticks_fwd * self.forward_direction
            ts = raw_ticks_str * self.strafe_direction
            hd = (raw_heading_deg + 360.0) % 360.0

            if self._first_read:
                self._prev_ticks_fwd = tf
                self._prev_ticks_str = ts
                self._prev_heading_deg = hd
                self._first_read = False
                self._last_update_time = now
                self._raw_ticks_forward = raw_ticks_fwd
                self._raw_ticks_strafe = raw_ticks_str
                self._raw_heading_deg = raw_heading_deg
                return

            d_ticks_fwd = tf - self._prev_ticks_fwd
            d_ticks_str = ts - self._prev_ticks_str

            # Разница угла в градусах со знаком [-180, 180)
            d_heading_deg = (hd - self._prev_heading_deg + 180.0) % 360.0 - 180.0
            d_heading_rad = math.radians(d_heading_deg)

            # Перевод тиков в миллиметры
            d_fwd_mm = float(d_ticks_fwd) / max(1e-6, self.ticks_per_mm_forward)
            d_str_mm = float(d_ticks_str) / max(1e-6, self.ticks_per_mm_strafe)

            # Компенсация дуги при наличии смещения осей энкодеров от центра вращения
            d_fwd_trans = d_fwd_mm - self.y_pod_offset * d_heading_rad
            d_str_trans = d_str_mm + self.x_pod_offset * d_heading_rad

            # Средний угол робота за интервал времени
            avg_heading_rad = math.radians((self._prev_heading_deg + d_heading_deg * 0.5) % 360.0)

            # Перевод локального перемещения робота в глобальные координаты поля (X, Y)
            cos_h = math.cos(avg_heading_rad)
            sin_h = math.sin(avg_heading_rad)

            dx = d_fwd_trans * cos_h - d_str_trans * sin_h
            dy = d_fwd_trans * sin_h + d_str_trans * cos_h

            self._x += dx
            self._y += dy
            self._heading = hd

            # Расчет мгновенных скоростей
            self._vx = dx / dt
            self._vy = dy / dt
            self._omega = d_heading_deg / dt

            self._prev_ticks_fwd = tf
            self._prev_ticks_str = ts
            self._prev_heading_deg = hd
            self._raw_ticks_forward = raw_ticks_fwd
            self._raw_ticks_strafe = raw_ticks_str
            self._raw_heading_deg = raw_heading_deg
            self._last_update_time = now

    # =========================================================================
    # Публичный интерфейс управления и получения данных
    # =========================================================================

    def get_pose(self) -> Tuple[float, float, float]:
        """Возвращает текущую позу (X мм, Y мм, Heading градусы)."""
        with self._lock:
            return self._x, self._y, self._heading

    def get_x(self) -> float:
        """Координата X в миллиметрах."""
        with self._lock:
            return self._x

    def get_y(self) -> float:
        """Координата Y в миллиметрах."""
        with self._lock:
            return self._y

    def get_heading(self) -> float:
        """Угол ориентации робота в градусах [0, 360)."""
        with self._lock:
            return self._heading

    def get_heading_deg(self) -> float:
        """Угол ориентации робота в градусах [0, 360)."""
        with self._lock:
            return self._heading

    def get_heading_rad(self) -> float:
        """Угол ориентации робота в радианах [0, 2*pi)."""
        with self._lock:
            return math.radians(self._heading)

    def get_ticks(self) -> Tuple[int, int]:
        """Возвращает сырые тики (forward_ticks, strafe_ticks)."""
        with self._lock:
            return self._raw_ticks_forward, self._raw_ticks_strafe

    def get_velocities(self) -> Tuple[float, float, float]:
        """Возвращает скорости (vx_mm_s, vy_mm_s, omega_deg_s)."""
        with self._lock:
            return self._vx, self._vy, self._omega

    def set_ticks_per_mm(self, forward: float, strafe: Optional[float] = None) -> None:
        """
        Устанавливает калибровочные коэффициенты тиков на миллиметр.
        Формула калькулятора: ticks_per_mm = (PPR * 4) / (PI * диаметр_мм).
        """
        with self._lock:
            self.ticks_per_mm_forward = float(forward)
            self.ticks_per_mm_strafe = float(strafe) if strafe is not None else float(forward)
        print(f"[Pinpoint] Калибровка установлена: Fwd={self.ticks_per_mm_forward:.4f} тиков/мм, Str={self.ticks_per_mm_strafe:.4f} тиков/мм")

    def set_pod_offsets(self, x_offset_mm: float, y_offset_mm: float) -> None:
        """Устанавливает смещение осей одометров от центра вращения робота (в мм)."""
        with self._lock:
            self.x_pod_offset = float(x_offset_mm)
            self.y_pod_offset = float(y_offset_mm)

    def reset_pose(self, x: float = 0.0, y: float = 0.0, heading: float = 0.0) -> None:
        """Сбрасывает текущую позу робота (по умолчанию в 0 мм, 0 мм, 0°)."""
        with self._lock:
            self._x = float(x)
            self._y = float(y)
            self._heading = float(heading) % 360.0
            self._first_read = True

        # Отправка команды сброса на ESP32
        if self._using_spi and self._spi:
            try:
                # Байт 'R' (0x52) сообщает ESP32 обнулить счетчики тиков
                reset_cmd = [ord("R")] + [0x00] * (PACKET_SIZE - 1)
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

        print(f"[Pinpoint] Поза сброшена: X={x:.1f} мм, Y={y:.1f} мм, Heading={heading:.1f}°")

    def is_connected(self) -> bool:
        """Проверяет статус подключения к датчику Pinpoint."""
        return self._connected and (time.time() - self._last_update_time < 1.0 if self._last_update_time > 0 else True)

    def update(self) -> None:
        """Метод ручного обновления (при вызове из PedroLib Localizer)."""
        pass

    # =========================================================================
    # Методы совместимости с Java PedroPathing PinpointDriver API
    # =========================================================================

    def setOffsets(self, x: float, y: float, units: str = "MM") -> None:
        scale = 25.4 if "INCH" in str(units).upper() else 1.0
        self.set_pod_offsets(x * scale, y * scale)

    def setEncoderResolution(self, ticks_per_unit: Union[float, str], units: Optional[str] = "MM") -> None:
        if isinstance(ticks_per_unit, str):
            # Стандартные профили GoBilda
            if "4_BAR" in ticks_per_unit:
                tpm = 13.26291192
            else:
                tpm = DEFAULT_TICKS_PER_MM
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
