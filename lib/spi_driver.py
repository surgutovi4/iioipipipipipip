import sys

try:
    import spidev
    HAS_SPIDEV = True
except ImportError:
    HAS_SPIDEV = False

SPI_BUS      = 0
SPI_DEVICE   = 0
SPI_SPEED_HZ = 100_000
SPI_MODE     = 0

START_BYTE = 255
STOP_BYTE  = 254
NEUTRAL    = 127

MOTOR_COUNT = 8
SERVO_COUNT = 12
PACKET_SIZE = 1 + MOTOR_COUNT + SERVO_COUNT + 1


def _clamp(value: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def float_to_byte(value: float) -> int:
    try:
        val = float(value)
        val = _clamp(val)
        # Мертвая зона около нуля для исключения микрошумов геймпада
        if abs(val) < 0.015:
            return NEUTRAL
        # Строгое отображение в диапазон 1..253 (нейтраль 127),
        # чтобы в данных никогда не встречались STOP_BYTE (254) и START_BYTE (255)
        b = int(round((val + 1.0) * 126.0)) + 1
        return max(1, min(253, b))
    except (ValueError, TypeError):
        return NEUTRAL


def servo_to_byte(value) -> int:
    if value is None:
        return 0
    try:
        val = float(value)
        val = _clamp(val)
        # Строгое отображение в диапазон 1..253 (нейтраль 127 для 0.0),
        # где 1 = 0°, 127 = 90°, 253 = 180°
        b = int(round((val + 1.0) * 126.0)) + 1
        return max(1, min(253, b))
    except (ValueError, TypeError):
        return 0


class SPIDriver:
    def __init__(self, bus: int = SPI_BUS, device: int = SPI_DEVICE):
        self._spi = None
        self._enabled = False

        if HAS_SPIDEV:
            try:
                self._spi = spidev.SpiDev()
                self._spi.open(bus, device)
                self._spi.max_speed_hz = SPI_SPEED_HZ
                self._spi.mode = SPI_MODE
                self._enabled = True
            except (OSError, IOError, Exception) as e:
                print(f"[SPIDriver] [!] SPI недоступен: {e}. Работа в режиме эмуляции.")
        else:
            print("[SPIDriver] [!] Модуль 'spidev' не установлен. Работа в режиме эмуляции.")

    def send(self, motors: list[float] = None, servos: list = None) -> list[int]:
        motors_in = motors if isinstance(motors, (list, tuple)) else []
        servos_in = servos if isinstance(servos, (list, tuple)) else []

        motor_bytes = [float_to_byte(v) for v in motors_in[:MOTOR_COUNT]]
        servo_bytes = [servo_to_byte(v) for v in servos_in[:SERVO_COUNT]]

        while len(motor_bytes) < MOTOR_COUNT:
            motor_bytes.append(NEUTRAL)

        while len(servo_bytes) < SERVO_COUNT:
            servo_bytes.append(0)

        packet = [START_BYTE] + motor_bytes + servo_bytes + [STOP_BYTE]

        if self._enabled and self._spi is not None:
            try:
                self._spi.xfer2(packet)
            except (OSError, IOError, Exception) as e:
                print(f"[SPIDriver] Ошибка передачи SPI: {e}")

        return packet

    def stop(self) -> None:
        self.send(motors=[0.0] * MOTOR_COUNT, servos=None)

    def close(self) -> None:
        self.stop()
        if self._enabled and self._spi is not None:
            try:
                self._spi.close()
            except Exception:
                pass
            self._enabled = False
