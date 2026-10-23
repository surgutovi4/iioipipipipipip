# 🤖 Eternity Control Hub 2.0 — Документация проекта

> Аналог REV Control Hub для соревнований Лиги Технологий (FTC-подобный формат).
> Система управления роботом через Wi-Fi: оператор запускает Driver Station GUI на ноутбуке,
> Control Hub-сервер крутится на Raspberry Pi (роботе), одометрия Pinpoint считывается по USB (ESP32),
> а моторы и сервоприводы управляются через Arduino Mega по SPI.

---

## 🗂️ Структура проекта

```
control hub/
├── plan.md                       ← этот файл (документация + архитектура)
├── deploy.bat                    ← скрипт деплоя для Windows (ввод IP, очистка процессов, автостарт)
├── deploy.sh                     ← скрипт деплоя для Linux/Mac (ввод IP, очистка процессов, автостарт)
│
├── hub/                          ← серверная часть (крутится на Raspberry Pi)
│   ├── chn.py                    ← Control Hub сервер (Watchdog 250мс, INIT/START/STOP, BT)
│   └── config.py                 ← все настройки: пути, порт, таймауты, файлы логов
│
├── station/                      ← клиентская часть (ноутбук оператора)
│   ├── main.py                   ← Driver Station GUI Tkinter (полный рабочий интерфейс)
│   ├── dsn.py                    ← Driver Station CLI (консольная резервная версия)
│   └── network_conf.json         ← IP и порт робота
│
├── programs/                     ← роботные программы (TeleOp / Auto)
│   ├── teleop_v1.py              ← боевой TeleOp (2 геймпада Start+A/B, Field-Centric)
│   └── auto_example.py           ← автономный период (Pinpoint + Navigator по точкам)
│
├── arduino/                      ← прошивка для Arduino
│   └── sketch_may1a.ino          ← чтение SPI, управление 8 ESC и 12 сервами (Failsafe 250мс)
└── lib/                          ← библиотеки робота
    ├── eternity.py               ← главный SDK-модуль для импорта (from eternity import ...)
    ├── devices.py                ← ООП-обёртки для серв и моторов (toggle, set, get)
    ├── pinpoint.py               ← драйвер ESP32 Pinpoint одометрии по USB (115200 бод)
    ├── mecanum_drive.py          ← базовое Меканум-шасси (настраиваемые пины + инверсии)
    ├── field_centric.py          ← Field-Centric управление для Меканум-шасси
    ├── tank_drive.py             ← танковое (дифференциальное) шасси
    ├── navigator.py              ← автономное движение по точкам одометрии (Point-to-Point)
    ├── gamepads.py               ← менеджер 2 геймпадов с детекцией Start+A и Start+B (кнопки, клики, дедзоны)
    ├── calibrate.py              ← утилита разовой калибровки геймпада (сохранение по GUID)
    ├── gamepad_calibrations.json ← сохраненные профили калибровки геймпадов
    ├── spi_driver.py             ← низкоуровневый 22-байтовый SPI драйвер
    ├── robot.py                  ← высокоуровневый фасад Robot и runner OpMode
    └── PedroLib/                 ← траекторная библиотека по кривым Безье (аналог PedroPathing)
        ├── math/                 ← Pose, Vector2D, Velocity, Twist, Matrix
        ├── curves/               ← BezierCurve, Line, CompoundCurve, BasisMatrix
        ├── paths/                ← Paths, Path, AtomicPath, CompoundPath, Interpolator
        ├── controllers/          ← PIDController, PiecewiseController, KalmanFilter
        ├── drivetrain/           ← MecanumDrivetrain, DrivePowers, max_scaling
        ├── localization/         ← PinpointLocalizer, MotionState
        ├── algorithm/            ← Foresight, ForesightPowerAllocator, ForesightConfig
        └── follower/             ← Follower (FollowerMode, follow, hold, follow_and_wait)
```

---

## 🏗️ Архитектура системы

```text
[Ноутбук оператора]                              [Raspberry Pi — Робот]
   station/main.py (GUI)                               hub/chn.py
  - Кнопка ГОТОВ/СТАРТ/СТОП     ──── TCP:65432 ────►  (Control Hub Server + Watchdog 250ms)
  - Heartbeat (80 мс)                                        │
  - Потоковые логи                                           ├─► programs/teleop_v1.py
  - Bluetooth Менеджер                                       ├─► programs/auto_example.py
                                                             │
[2 Геймпада Bluetooth] ── BT ──► lib/gamepads.py ────────────┤
  Start+A -> Driver 1 (Шасси)                                │
  Start+B -> Driver 2 (Манипулятор)                          │
                                                             ├─► lib/pinpoint.py (USB Serial: 115200)
                                                             │   └── [ESP32 Pinpoint Одометрия]
                                                             │
                                                             └─► lib/spi_driver.py (SPI: 22 байта)
                                                                 └── [Arduino Mega 2560]
                                                                     ├── 8 ESC моторов (пины 2..9)
                                                                     └── 12 Сервоприводов (10..13, 22..29)
```

---

## 📡 Протокол общения (TCP, порт 65432)

| Команда | Направление | Описание |
| :--- | :--- | :--- |
| `HEARTBEAT` | DS → Hub | Сторожевой пинг (раз в 80 мс). Если ответа нет >250 мс — моторы стоп. |
| `GET_LIST` | DS → Hub | Список `.py` файлов из `programs/`. |
| `INIT:<filename>` | DS → Hub | Очищает `match_latest.log`, запускает программу в ожидании `wait_for_start()`. |
| `START` | DS → Hub | Создает флаг старта, программа начинает выполнять движения. |
| `STOP` | DS → Hub | Мгновенная остановка процесса и перевод всех моторов в нейтраль. |
| `STATUS` | DS → Hub | Текущий статус: `IDLE`, `INITIALIZED:<name>`, `RUNNING:<name>`. |
| `LOGS:<offset>` | DS → Hub | Потоковое чтение новых строк лога матча с указанного байтового смещения. |
| `BT_SCAN` | DS → Hub | Поиск Bluetooth-устройств через `bluetoothctl` (возвращает `MAC\|Name`). |
| `BT_PAIR:<mac>` | DS → Hub | Выполняет сопряжение и доверие устройства на Raspberry Pi. |

---

## 🎮 Логика работы с геймпадами (Driver 1 / Driver 2)

1. **Калибровка (1 раз навсегда)**:
   * Запускается `python3 lib/calibrate.py`.
   * Выбирается джойстик, проходятся 3 шага (центр $\rightarrow$ оси $\rightarrow$ пределы).
   * Калибровка сохраняется в `gamepad_calibrations.json` под постоянным аппаратным `GUID` и `Name`.
2. **Перед матчем**:
   * В GUI нажимается **«Bluetooth / Геймпады»** для подключения геймпадов.
   * На первом геймпаде нажимается **`Start + A`** $\rightarrow$ регистрируется **Driver 1 (Водитель)**.
   * На втором геймпаде нажимается **`Start + B`** $\rightarrow$ регистрируется **Driver 2 (Оператор)**.
   * В программе `teleop_v1.py` обращение идет через `robot.gamepads.driver1` и `robot.gamepads.driver2`.

---

## 🧭 Навигация и кинематика

1. **`lib/mecanum_drive.py`**:
   * Пользователь сам назначает порты и инверсии:
     ```python
     mecanum = robot.create_mecanum(fl=0, fr=1, bl=2, br=3, invert_fr=True, invert_br=True)
     mecanum.drive(x=strafe, y=forward, turn=turn)
     ```
2. **`lib/field_centric.py`**:
   * Автоматически поворачивает вектор движения относительно угла с ESP32 Pinpoint:
     ```python
     field_drive = robot.create_field_centric(mecanum)
     field_drive.drive(x_field=strafe, y_field=forward, turn=turn)
     field_drive.reset_heading()  # Сброс ориентации носа
     ```
3. **`lib/tank_drive.py`**:
   * Танковый / дифференциальный привод:
     ```python
     tank = robot.create_tank(left_motors=[0, 2], right_motors=[1, 3], invert_right=True)
     tank.arcade_drive(throttle=0.8, turn=0.2)
     ```
4. **`lib/navigator.py`**:
   * Автономное движение в точку поля $(X, Y, \text{Heading})$ в миллиметрах (Point-to-Point):
     ```python
     nav = robot.navigator
     nav.move_to(x=500, y=1200, heading=90.0, max_speed=0.7)
     ```
5. **`lib/PedroLib/`**:
   * Продвинутое автономное движение по сплайнам Безье с прогнозом торможения (Foresight):
     ```python
     from eternity import Paths, Pose
     path = Paths.through(Pose(0, 0, 0), Pose(400, 300, 0), Pose(800, 1000, 0)).linear_deg(0, 45)
     robot.follow(path, timeout_sec=5.0)
     ```
