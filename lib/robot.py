import time
import os
import sys
from typing import Optional, Union, List, Callable

from spi_driver import SPIDriver, MOTOR_COUNT, SERVO_COUNT
from pinpoint import Pinpoint
from mecanum_drive import MecanumDrive
from field_centric import FieldCentricDrive
from tank_drive import TankDrive
from navigator import Navigator
from gamepads import GamepadsManager, Gamepad
from devices import ServoDevice, MotorDevice


class _DeviceAccessor:
    def __init__(self, factory_func):
        self._factory = factory_func

    def __getitem__(self, item):
        return self._factory(item)


class Robot:
    def __init__(self, init_pinpoint: bool = True, init_gamepads: bool = True):
        self.driver = SPIDriver()
        self._motors = [0.0] * MOTOR_COUNT
        self._servos = [None] * SERVO_COUNT

        self.pinpoint = Pinpoint() if init_pinpoint else None
        self.gamepads = GamepadsManager() if init_gamepads else None
        self.camera = None

        self._chassis: Optional[Union[MecanumDrive, TankDrive]] = None
        self._field_drive: Optional[FieldCentricDrive] = None
        self._navigator: Optional[Navigator] = None
        self._follower = None

        self._is_active = True
        self.start_flag_file = '/tmp/ftc_match_started' if os.name != 'nt' else os.path.join(os.environ.get('TEMP', '.'), 'ftc_match_started')

        self.servo = self._get_servo_device
        self.servo_list = _DeviceAccessor(self._get_servo_device)
        self.motor = self._get_motor_device
        self.motor_list = _DeviceAccessor(self._get_motor_device)

        print("[Robot] Система Eternity Robot готова.")

    def _send(self) -> None:
        self.driver.send(motors=self._motors, servos=self._servos)

    def _get_servo_device(self, index: int) -> ServoDevice:
        if not (0 <= index < SERVO_COUNT):
            raise IndexError(f"Индекс сервопривода {index} вне диапазона (0..{SERVO_COUNT-1})")
        return ServoDevice(self, index)

    def _get_motor_device(self, index: int) -> MotorDevice:
        if not (0 <= index < MOTOR_COUNT):
            raise IndexError(f"Индекс мотора {index} вне диапазона (0..{MOTOR_COUNT-1})")
        return MotorDevice(self, index)

    def mecanum(
        self,
        fl: int, fr: int, bl: int, br: int,
        invert_fl: bool = False, invert_fr: bool = False,
        invert_bl: bool = False, invert_br: bool = False,
    ) -> MecanumDrive:
        self._chassis = MecanumDrive(
            driver=self,
            fl=fl, fr=fr, bl=bl, br=br,
            invert_fl=invert_fl, invert_fr=invert_fr,
            invert_bl=invert_bl, invert_br=invert_br
        )
        return self._chassis

    def field_centric(self, invert_gyro: bool = False) -> FieldCentricDrive:
        if not isinstance(self._chassis, MecanumDrive):
            raise RuntimeError("Сначала настройте меканум-шасси через robot.mecanum(...)!")

        heading_src = self.pinpoint.get_heading if self.pinpoint else (lambda: 0.0)
        self._field_drive = FieldCentricDrive(mecanum=self._chassis, heading_source=heading_src, invert_gyro=invert_gyro)
        return self._field_drive

    def operator_centric(self, invert_gyro: bool = False) -> FieldCentricDrive:
        """Псевдоним field_centric(): движение относительно оператора."""
        return self.field_centric(invert_gyro=invert_gyro)

    def operator_drive(self, invert_gyro: bool = False) -> FieldCentricDrive:
        """Псевдоним field_centric(): движение относительно оператора."""
        return self.field_centric(invert_gyro=invert_gyro)

    def tank(
        self,
        left_motors: Union[int, List[int]],
        right_motors: Union[int, List[int]],
        invert_left: Union[bool, List[bool]] = False,
        invert_right: Union[bool, List[bool]] = False,
    ) -> TankDrive:
        self._chassis = TankDrive(
            driver=self,
            left_motors=left_motors,
            right_motors=right_motors,
            invert_left=invert_left,
            invert_right=invert_right
        )
        return self._chassis

    def drive(self, x: float = 0.0, y: float = 0.0, turn: float = 0.0, speed_scale: float = 1.0) -> None:
        if self._field_drive is not None:
            self._field_drive.drive(x_field=x, y_field=y, turn=turn, speed_scale=speed_scale)
        elif isinstance(self._chassis, MecanumDrive):
            self._chassis.drive(x=x, y=y, turn=turn, speed_scale=speed_scale)
        elif isinstance(self._chassis, TankDrive):
            self._chassis.arcade_drive(throttle=y, turn=turn, speed_scale=speed_scale)
        else:
            print("[Robot] [!] Шасси не настроено! Вызовите robot.mecanum() или robot.tank() в init().")

    def get_heading(self) -> float:
        """Текущий угол ориентации робота в градусах относительно нуля оператора."""
        if self._field_drive is not None:
            return self._field_drive.get_heading()
        elif self.pinpoint is not None:
            return self.pinpoint.get_heading()
        return 0.0

    def reset_heading(self, new_angle_deg: float = 0.0) -> None:
        """Сброс текущего угла ориентации относительно оператора (0.0° = вперед)."""
        if self._field_drive:
            self._field_drive.reset_heading(new_angle_deg)
        if self.pinpoint:
            self.pinpoint.reset_pose(heading=new_angle_deg)

    @property
    def navigator(self) -> Navigator:
        if self._navigator is None:
            if not self._chassis:
                raise RuntimeError("Сначала настройте шасси robot.mecanum() или robot.tank()!")
            if not self.pinpoint:
                raise RuntimeError("Для Navigator требуется модуль Pinpoint!")
            self._navigator = Navigator(chassis=self._chassis, pinpoint=self.pinpoint)
        return self._navigator

    @property
    def follower(self):
        """Возвращает экземпляр PedroLib Follower, связанный с текущим шасси и Pinpoint."""
        if self._follower is None:
            if not self._chassis:
                raise RuntimeError("Сначала настройте шасси robot.mecanum()!")
            if not self.pinpoint:
                raise RuntimeError("Для Pedro Follower требуется модуль Pinpoint!")
            from PedroLib import Follower, MecanumDrivetrain, PinpointLocalizer
            dt = MecanumDrivetrain(mecanum_chassis=self._chassis)
            loc = PinpointLocalizer(pinpoint_driver=self.pinpoint)
            self._follower = Follower(localizer=loc, drivetrain=dt)
        return self._follower

    @property
    def pedro(self):
        """Шорткат для robot.follower."""
        return self.follower

    def follow(self, path, timeout_sec: float = 10.0) -> bool:
        """Синхронный запуск следования по траектории PedroLib с ожиданием завершения."""
        return self.follower.follow_and_wait(path, timeout_sec=timeout_sec, sleep_fn=self.sleep)

    @property
    def driver1(self) -> Gamepad:
        return self.gamepads.driver1 if self.gamepads else None

    @property
    def driver2(self) -> Gamepad:
        return self.gamepads.driver2 if self.gamepads else None

    def update(self) -> None:
        if self.gamepads:
            self.gamepads.update()

    def wait_for_start(self, check_interval: float = 0.03, timeout: Optional[float] = None) -> None:
        is_match_mode = os.environ.get("ETERNITY_MATCH_MODE") == "1"
        has_cli_nowait = "--nowait" in sys.argv or "--no-wait" in sys.argv

        if has_cli_nowait:
            print("[Robot] Флаг --nowait: немедленный старт без ожидания.")
            return

        if is_match_mode:
            print("[Robot] [INIT] Инициализация завершена. Ожидание сигнала СТАРТ от Driver Station...")
        else:
            print("[Robot] [INIT] Прямой запуск (без Driver Station). Ожидание нажатия кнопки START (или A) на геймпаде...")

        start_time = time.time()
        while self._is_active:
            # 1. Сигнал СТАРТ от Driver Station (в режиме матча)
            if is_match_mode and os.path.exists(self.start_flag_file):
                print("[Robot] [>>>] СИГНАЛ СТАРТ ПОЛУЧЕН (Driver Station)! МАТЧ НАЧАЛСЯ!")
                return

            # 2. Кнопка Start или A на подключенном геймпаде
            if self.gamepads:
                self.gamepads.update()
                d1 = self.gamepads.driver1
                if d1 and d1.is_connected():
                    if d1.start_pressed or d1.a_pressed or d1.was_pressed("start") or d1.was_pressed("a"):
                        print("[Robot] [>>>] СИГНАЛ СТАРТ ПОЛУЧЕН (Кнопка геймпада)! СТАРТ!")
                        return

            # 3. Таймаут, только если он был явно задан разработчиком (по умолчанию None)
            if timeout is not None and (time.time() - start_time) >= timeout:
                print("[Robot] [>>>] СТАРТ ПО ТАЙМАУТУ!")
                return

            time.sleep(check_interval)

    def is_running(self) -> bool:
        if self.gamepads:
            self.gamepads.update()
        return self._is_active

    def sleep(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end and self._is_active:
            time.sleep(min(0.01, max(0.001, end - time.time())))

    def stop_all(self) -> None:
        for i in range(MOTOR_COUNT):
            self._motors[i] = 0.0
        self._send()

    def start_camera(self, port: int = 8080, **kwargs):
        """
        Запускает фоновый сервер трансляции USB-камеры (автопоиск во всех портах).
        Позволяет просматривать видео с любого устройства в сети: http://<IP>:port

        Поддерживаемые параметры:
          - flip_180 (bool): Переворот изображения на 180° (вверх ногами).
          - crosshair_enabled (bool): Включение/выключение прицела.
          - crosshair_scale (float): Масштаб прицела (1.0 = обычный, >1 больше, <1 меньше).
          - crosshair_offset_x (int): Смещение прицела по X (+ вправо, - влево, 0 = центр).
          - crosshair_offset_y (int): Смещение прицела по Y (+ вниз, - вверх, 0 = центр).
        """
        if self.camera is None:
            from camera import CameraServer
            self.camera = CameraServer(port=port, **kwargs)
            self.camera.start()
        else:
            if 'flip_180' in kwargs:
                self.camera.flip_180 = kwargs['flip_180']
            if 'crosshair_enabled' in kwargs:
                self.camera.crosshair_enabled = kwargs['crosshair_enabled']
            if 'crosshair_scale' in kwargs:
                self.camera.crosshair_scale = kwargs['crosshair_scale']
            if 'crosshair_offset_x' in kwargs:
                self.camera.crosshair_offset_x = kwargs['crosshair_offset_x']
            if 'crosshair_offset_y' in kwargs:
                self.camera.crosshair_offset_y = kwargs['crosshair_offset_y']
        return self.camera

    def stop_camera(self) -> None:
        """Останавливает сервер трансляции камеры и освобождает USB-устройство."""
        if self.camera is not None:
            try:
                self.camera.stop()
            except Exception:
                pass
            self.camera = None

    def close(self) -> None:
        self._is_active = False
        self.stop_all()
        self.driver.close()
        if self.pinpoint:
            self.pinpoint.close()
        if self.camera is not None:
            self.stop_camera()
        print("[Robot] Ресурсы освобождены.")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def run_opmode(init_fn: Callable[[Robot], None], go_fn: Callable[[Robot], None]):
    with Robot() as robot:
        try:
            print("--- [1/2] БЛОК ИНИЦИАЛИЗАЦИИ (INIT) ---")
            init_fn(robot)
            robot.wait_for_start()
            print("--- [2/2] ОСНОВНОЕ ТЕЛО ПРОГРАММЫ (GO) ---")
            go_fn(robot)
        except KeyboardInterrupt:
            print("\n[OpMode] Программа прервана оператором.")
        except Exception as e:
            print(f"\n[OpMode] Ошибка выполнения: {e}")
            import traceback
            traceback.print_exc()
        finally:
            robot.stop_all()
