# ⚡ Eternity Control Hub 2.0 — Полное руководство по SDK и быстрой разработке

> Это практическое руководство по написанию программ для робота (`TeleOp` и `Auto`).
> Содержит готовые шаблоны, шпаргалку по всем методам, правильные импорты и сниппеты для максимальной скорости кодинга.

---

## 📑 Содержание
1. [Быстрый старт (Готовые шаблоны)](#-быстрый-старт-готовые-шаблоны)
2. [Импорт библиотек и структура файлов](#-импорт-библиотек-и-структура-файлов)
3. [Жизненный цикл OpMode](#-жизненный-цикл-opmode)
4. [Объект Robot (Основной фасад)](#-объект-robot-основной-фасад)
5. [Моторы и Сервоприводы](#-моторы-и-сервоприводы)
6. [Управление шасси (Mecanum, Field-Centric, Tank)](#-управление-шасси)
7. [Геймпады (Driver 1 & Driver 2)](#-геймпады-driver-1--driver-2)
8. [Одометрия Pinpoint (ESP32)](#-одометрия-pinpoint-esp32)
9. [Автономная навигация (Navigator)](#-автономная-навигация-navigator)
10. [Шпаргалка частых сниппетов и паттернов](#-шпаргалка-частых-сниппетов)

---

## 🚀 Быстрый старт (Готовые шаблоны)

Все программы создаются в папке `programs/`. Вы можете скопировать один из готовых шаблонов ниже и сразу писать логику.

### 🎮 Шаблон 1: TeleOp (Ручное управление)

```python
import sys
import os

# Подключаем папку lib
_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from eternity import run_opmode

def init(robot):
    """Выполняется при нажатии кнопки ИНИТ на Driver Station"""
    # 1. Настройка меканум-шасси (порты моторов 0, 1, 2, 3)
    robot.mecanum(
        fl=0, fr=1, bl=2, br=3,
        invert_fl=False, invert_fr=True,
        invert_bl=False, invert_br=True
    )
    # 2. Включаем ориентацию относительно поля (Field-Centric)
    robot.field_centric()

    # 3. Начальные позиции сервоприводов
    robot.servo(0).set(-1.0) # Захват открыт
    robot.servo(1).set(0.0)  # Локоть по центру

    print("[TeleOp] Инициализирован. Нажмите Start+A (Driver 1) и Start+B (Driver 2).")

def go(robot):
    """Выполняется после нажатия кнопки СТАРТ на Driver Station"""
    d1 = robot.driver1 # Водитель (шасси)
    d2 = robot.driver2 # Оператор (механизмы)

    d1.set_deadzone(0.04).set_curve(1.2)
    d2.set_deadzone(0.04)

    while robot.is_running():
        # Сброс угла поля (на случай сбития)
        if d1.y_pressed:
            robot.reset_heading()

        # Движение шасси: x (стрейф), y (вперед/назад), turn (поворот)
        speed = 0.70 + (0.30 * d1.rt) # При зажатом RT — турбо 100%
        robot.drive(x=d1.left_stick_x, y=d1.left_stick_y, turn=d1.right_stick_x, speed_scale=speed)

        # Подъемник на мотор 4 (управление триггерами LT/RT оператора)
        robot.motor(4).set(d2.rt - d2.lt)

        # Захват на серво 0 (переключение A)
        if d2.a_pressed:
            robot.servo(0).toggle(pos_a=-1.0, pos_b=1.0)

        robot.sleep(0.02) # Небольшая пауза для разгрузки CPU

if __name__ == "__main__":
    run_opmode(init, go)
```

---

### 🤖 Шаблон 2: Auto (Автономный период)

```python
import sys
import os

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from eternity import run_opmode

def init(robot):
    # Шасси
    robot.mecanum(
        fl=0, fr=1, bl=2, br=3,
        invert_fl=False, invert_fr=True,
        invert_bl=False, invert_br=True
    )
    # Сброс координат одометрии в (0, 0, 0°)
    if robot.pinpoint:
        robot.pinpoint.reset_pose(x=0.0, y=0.0, heading=0.0)

    robot.servo(0).set(-1.0) # Захват закрыт/открыт
    print("[Auto] Робот откалиброван и готов к старту.")

def go(robot):
    nav = robot.navigator

    # 1. Едем вперед на 1000 мм (1 метр)
    nav.move_to(x=0, y=1000, heading=0.0, max_speed=0.7, timeout_sec=4.0)
    robot.sleep(0.1)

    # 2. Срабатывание механизма (например, сброс элемента)
    robot.servo(0).set(1.0)
    robot.sleep(0.5)

    # 3. Едем вправо со смещением и поворотом на 90 градусов
    nav.move_to(x=600, y=1000, heading=90.0, max_speed=0.6, timeout_sec=4.0)
    robot.sleep(0.1)

    # 4. Возврат на базу
    nav.move_to(x=0, y=0, heading=0.0, max_speed=0.8, timeout_sec=5.0)
    print("[Auto] Автоном завершен.")

if __name__ == "__main__":
    run_opmode(init, go)
```

---

## 📦 Импорт библиотек и структура файлов

### Стандартная шапка любого скрипта в `programs/`
Чтобы Python нашел библиотеки из папки `lib/`, в начале каждого файла программы обязательно добавьте:

```python
import sys
import os

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)
```

### Экспорт из `eternity`
Главный модуль `eternity` предоставляет все необходимые классы:

```python
from eternity import (
    Robot,              # Главный фасад робота
    run_opmode,         # Запуск программы через цикл Init -> Start
    MecanumDrive,       # Класс меканум-шасси
    FieldCentricDrive,  # Класс Field-Centric
    TankDrive,          # Класс дифференциального шасси
    Navigator,          # Модуль автонома Point-to-Point
    Pinpoint,           # Драйвер одометрии ESP32
    Gamepad,            # Класс одного джойстика
    GamepadsManager,    # Менеджер джойстиков
    ServoDevice,        # Обертка сервопривода
    MotorDevice,        # Обертка мотора
)
```

> **Совет:** В 99% случаев для написания программы достаточно импортировать только `from eternity import run_opmode`.

---

## ⚙️ Жизненный цикл OpMode

Программа выполняется под управлением раннера `run_opmode(init_fn, go_fn)`:

```
[Driver Station: INIT]  ──► init(robot)  ──► robot.wait_for_start() (Ожидание)
                                                      │
[Driver Station: START] ──────────────────────────────┴──► go(robot) (Матч)
                                                               │
[Driver Station: STOP]  ──────────────────────────────► robot.stop_all() (Безопасный стоп)
```

1. **`init(robot)`**:
   - Настраивает моторы, инверсии, начальные углы сервоприводов.
   - Сбрасывает одометрию (`robot.pinpoint.reset_pose(...)`).
   - Операторы во время этого этапа жмут `Start + A` и `Start + B` для привязки геймпадов.
2. **`go(robot)`**:
   - Выполняет основной цикл TeleOp (`while robot.is_running():`) или последовательность шагов Auto.
3. **Безопасность (Failsafe)**:
   - При прерывании или ошибке `run_opmode` автоматически вызывает `robot.stop_all()`, обнуляя скорости моторов.

---

## 🤖 Объект Robot (Основной фасад)

Объект `robot` передается параметром в функции `init(robot)` и `go(robot)`.

| Метод / Свойство | Описание | Пример |
| :--- | :--- | :--- |
| `robot.mecanum(...)` | Создает и настраивает Меканум-шасси | `robot.mecanum(fl=0, fr=1, bl=2, br=3, invert_fr=True, invert_br=True)` |
| `robot.field_centric()` | Включает Field-Centric поверх Меканум | `robot.field_centric()` |
| `robot.tank(...)` | Настраивает танковое шасси | `robot.tank(left_motors=[0,2], right_motors=[1,3], invert_right=True)` |
| `robot.drive(x, y, turn, speed_scale)` | Универсальное движение шасси | `robot.drive(x=0.5, y=1.0, turn=-0.2, speed_scale=0.8)` |
| `robot.reset_heading(deg=0.0)` | Сбрасывает текущий угол носа робота | `robot.reset_heading(0.0)` |
| `robot.servo(index)` | Возвращает объект `ServoDevice` (0..11) | `robot.servo(0).set(1.0)` |
| `robot.motor(index)` | Возвращает объект `MotorDevice` (0..7) | `robot.motor(4).set(0.8)` |
| `robot.driver1` | Геймпад первого пилота (Водитель) | `robot.driver1.left_stick_y` |
| `robot.driver2` | Геймпад второго пилота (Оператор) | `robot.driver2.a_pressed` |
| `robot.pinpoint` | Доступ к ESP32 Pinpoint одометрии | `robot.pinpoint.get_pose()` |
| `robot.navigator` | Модуль автономной навигации | `robot.navigator.move_to(500, 1000)` |
| `robot.is_running()` | Проверяет, не был ли нажат STOP | `while robot.is_running():` |
| `robot.sleep(seconds)` | Неблокирующая пауза с опросом событий | `robot.sleep(0.5)` |
| `robot.stop_all()` | Мгновенная остановка всех моторов и серв | `robot.stop_all()` |

---

## 🎛️ Моторы и Сервоприводы

Управление актуаторами через Arduino Mega (8 моторов ESC: индексы `0..7`, 12 сервоприводов: индексы `0..11`).

### 1. Сервоприводы (`robot.servo(i)`)
Диапазон значений: от `-1.0` до `1.0` (где `0.0` — центр).

```python
s = robot.servo(0) # Получаем серву №0

s.set(1.0)         # Установить позицию (крайнее правое положение)
s.set(-1.0)        # Крайнее левое положение
s.center()         # Установить в 0.0 (нейтраль)

current = s.get()  # Текущая заданная позиция

# Переключение между двумя позициями по клику кнопки:
s.toggle(pos_a=-1.0, pos_b=1.0)
```

### 2. Моторы ESC (`robot.motor(i)`)
Диапазон мощности: от `-1.0` (полный назад) до `1.0` (полный вперед), `0.0` — тормоз.

```python
m = robot.motor(4) # Получаем мотор №4

m.set(0.75)        # 75% мощности вперед
m.set(-0.5)        # 50% мощности назад
m.stop()           # Остановка (0.0)

current_pwr = m.get() # Текущая мощность
```

---

## 🏎️ Управление шасси

### 1. Меканум-шасси (Mecanum)
```python
# В init():
chassis = robot.mecanum(
    fl=0, fr=1, bl=2, br=3,              # Порты моторов: передний левый/правый, задний левый/правый
    invert_fl=False, invert_fr=True,     # Инверсии (обычно правая сторона инвертируется)
    invert_bl=False, invert_br=True
)

# В go():
# x: стрейф влево(-)/вправо(+), y: назад(-)/вперед(+), turn: поворот влево(-)/вправо(+)
robot.drive(x=d1.left_stick_x, y=d1.left_stick_y, turn=d1.right_stick_x, speed_scale=0.8)

# Прямые методы (если нужно без стиков):
chassis.forward(0.6)
chassis.backward(0.6)
chassis.strafe_left(0.5)
chassis.strafe_right(0.5)
chassis.turn_left(0.4)
chassis.turn_right(0.4)
chassis.stop()
```

### 2. Field-Centric (Ориентация по полю)
Робот движется вперед относительно зрителя/поля, независимо от того, куда повернут его нос.
```python
# В init():
robot.mecanum(fl=0, fr=1, bl=2, br=3, invert_fr=True, invert_br=True)
robot.field_centric() # Активируем Field-Centric поверх меканума

# В go():
# Вызов robot.drive(...) теперь автоматически учитывает угол одометрии!
robot.drive(x=d1.left_stick_x, y=d1.left_stick_y, turn=d1.right_stick_x)

# Сброс угла носа (например, перед началом раунда или если робот встал прямо к полю):
robot.reset_heading()
```

### 3. Танковое шасси (Tank / Differential Drive)
```python
# В init():
robot.tank(
    left_motors=[0, 2],
    right_motors=[1, 3],
    invert_left=False,
    invert_right=True
)

# В go():
robot.drive(x=0, y=d1.left_stick_y, turn=d1.right_stick_x)
```

---

## 🎮 Геймпады (Driver 1 & Driver 2)

### 📌 Привязка геймпадов:
* **`Start + A`** на геймпаде $\rightarrow$ Назначается как **Driver 1 (Водитель)**
* **`Start + B`** на геймпаде $\rightarrow$ Назначается как **Driver 2 (Оператор)**

### 🔧 Настройка отклика (Мертвые зоны и кривые):
```python
d1 = robot.driver1
d1.set_deadzone(0.05)  # Фильтрация дребезга центра (0.0 .. 0.5)
d1.set_curve(1.4)      # Экспонента чувствительности (1.0 = линейно, >1 = мягче в центре)
```

### 🕹️ Стики (Аналоговые оси от `-1.0` до `1.0`):
* `d1.left_stick_x` — левый стик по горизонтали (влево `-`, вправо `+`)
* `d1.left_stick_y` — левый стик по вертикали (назад `-`, вперед `+`) *[Инверсия Y уже учтена!]*
* `d1.right_stick_x` — правый стик по горизонтали (поворот)
* `d1.right_stick_y` — правый стик по вертикали

### ⚡ Триггеры (От `0.0` до `1.0`):
* `d1.lt` или `d1.left_trigger` — левый курок
* `d1.rt` или `d1.right_trigger` — правый курок

### 🔘 Кнопки (True / False):
| Кнопка | Зажата прямо сейчас (Hold) | Одиночный клик (Just Pressed) |
| :--- | :--- | :--- |
| **A / Крест** | `d1.a` | `d1.a_pressed` |
| **B / Круг** | `d1.b` | `d1.b_pressed` |
| **X / Квадрат** | `d1.x` | `d1.x_pressed` |
| **Y / Треугольник** | `d1.y` | `d1.y_pressed` |
| **Левый бампер (LB / L1)** | `d1.lb` | `d1.lb_pressed` |
| **Правый бампер (RB / R1)** | `d1.rb` | `d1.rb_pressed` |
| **Крестовина вверх** | `d1.dpad_up` | `d1.dpad_up_pressed` |
| **Крестовина вниз** | `d1.dpad_down` | `d1.dpad_down_pressed` |
| **Крестовина влево** | `d1.dpad_left` | `d1.dpad_left_pressed` |
| **Крестовина вправо** | `d1.dpad_right` | `d1.dpad_right_pressed` |
| **Start / Back** | `d1.start`, `d1.back` | `d1.start_pressed`, `d1.back_pressed` |

> 💡 **Правило:**
> * Для непрерывного действия (мотор крутится пока держишь) используйте **`d2.rb`**.
> * Для переключения режима/сервы (1 клик = 1 действие) используйте **`d2.a_pressed`**.

---

## 📍 Одометрия Pinpoint (ESP32)

Драйвер считывает точные координаты робота по USB на скорости 115200 бод в отдельном потоке.

```python
pp = robot.pinpoint

if pp and pp.is_connected():
    # 1. Получить всю позу кортежем (X мм, Y мм, Heading град)
    x, y, heading = pp.get_pose()

    # 2. Отдельные значения
    x_mm = pp.get_x()
    y_mm = pp.get_y()
    heading_deg = pp.get_heading()     # в градусах (-180..180)
    heading_rad = pp.get_heading_rad() # в радианах

    # 3. Сброс одометрии в заданную точку (по умолчанию 0,0,0)
    pp.reset_pose(x=0.0, y=0.0, heading=0.0)
```

---

## 🧭 Автономная навигация (Navigator)

Модуль `Navigator` использует координаты Pinpoint и П-регуляторы для перемещения робота по точкам поля.

```python
nav = robot.navigator

# 1. Перемещение в точку (X, Y) с поворотом на заданный угол Heading
success = nav.move_to(
    x=800.0,                    # Координата X (в миллиметрах)
    y=1200.0,                   # Координата Y (в миллиметрах)
    heading=90.0,               # Целевой угол носа (градусы, опционально)
    max_speed=0.7,              # Ограничение максимальной мощности (0.1..1.0)
    pos_tolerance_mm=20.0,      # Допустимая погрешность по расстоянию (мм)
    heading_tolerance_deg=2.5,  # Допустимая погрешность по углу (град)
    timeout_sec=4.5,            # Таймаут движения
    stop_on_arrival=True        # Остановить моторы по прибытию
)

# 2. Поворот на месте на заданный угол
nav.turn_to(
    target_heading_deg=180.0,
    max_speed=0.6,
    tolerance_deg=2.0,
    timeout_sec=3.0
)
```

---

## ⚡ Продвинутая навигация по кривым Безье: PedroLib (Foresight & Follower)

Библиотека `PedroLib` портирована из PedroPathing (FTC) и адаптирована для Eternity Control Hub 2.0.
Она позволяет роботу следовать по гладким кривым Безье без резких остановок в промежуточных точках, непрерывно прогнозируя тормозной путь и естественное замедление (`Foresight`).

### 1. Быстрый синхронный запуск (`robot.follow`)
```python
from eternity import Paths, Pose

# Путь через путевые точки с поворотом носа к 45°
path = Paths.through(
    Pose(0.0, 0.0, 0.0),
    Pose(400.0, 300.0, 0.0),
    Pose(800.0, 1000.0, 0.0)
).linear_deg(start_deg=0.0, end_deg=45.0)

# Робот плавно едет по кривой Безье с прогнозом торможения
robot.follow(path, timeout_sec=5.0)
```

### 2. Типы ориентации носа (Heading Interpolators)
* `.constant_deg(90.0)` — постоянный угол (робот всегда смотрит под 90° относительно поля).
* `.linear_deg(0.0, 90.0)` — плавный разворот носа от 0° до 90° во время движения.
* `.tangent()` — робот всегда направлен носом вперед по касательной к кривой.
* `.reverse_tangent()` — робот едет задом вперед по касательной к кривой.
* `.facing_point(Pose(x, y))` — нос робота непрерывно целится в заданную точку поля.

### 3. Асинхронный режим FTC-style (State Machine)
```python
follower = robot.follower
follower.follow(path)

while robot.is_running() and follower.is_busy():
    follower.update()
    
    # Здесь можно параллельно поднимать лифт или захватывать элементы
    if follower.distance_to_endpoint() < 200.0:
        robot.servo(0).set(1.0)
        
    robot.sleep(0.02)
```

---

## ⚡ Шпаргалка частых сниппетов

### 1. Лифт на мотор с управлением курками (LT / RT)
```python
# Если RT нажат — едем вверх, если LT — вниз. Если ничего не нажато — стоп.
lift_speed = d2.rt - d2.lt
robot.motor(4).set(lift_speed)
```

### 2. Снайпер-режим / Турбо-режим на шасси
```python
# Базовая скорость 60%, при зажатом RB — 30% (снайпер), при зажатом RT — 100% (турбо)
speed = 0.60
if d1.rb:
    speed = 0.30
elif d1.rt > 0.1:
    speed = 0.60 + 0.40 * d1.rt

robot.drive(x=d1.left_stick_x, y=d1.left_stick_y, turn=d1.right_stick_x, speed_scale=speed)
```

### 3. Захват (Гриппер) одной кнопкой (Toggle)
```python
if d2.a_pressed:
    new_pos = robot.servo(0).toggle(pos_a=-1.0, pos_b=1.0)
    print(f"[TeleOp] Гриппер переключен в {new_pos}")
```

### 4. Впускной механизм (Интейк) на бамперах
```python
if d2.rb:
    robot.motor(5).set(1.0)  # Засос
elif d2.lb:
    robot.motor(5).set(-1.0) # Выброс
else:
    robot.motor(5).stop()    # Остановка
```

### 5. Безопасная пауза в автономе
> ⚠️ **Важно:** Всегда используйте `robot.sleep(seconds)` вместо стандартного `time.sleep()`, так как `robot.sleep` продолжает опрашивать события и корректно реагирует на сигнал STOP.
```python
robot.sleep(0.5) # Пауза на полсекунды
```

---

## 🏆 Чек-лист перед выходом на матч

- [ ] Включен робот и Raspberry Pi (запущен `hub/chn.py`).
- [ ] Ноутбук подключен к Wi-Fi сети робота.
- [ ] Запущен GUI оператора (`python station/main.py`).
- [ ] В окне Driver Station горит зеленый статус **«СВЯЗЬ: ОК»**.
- [ ] Подключены 2 геймпада по Bluetooth:
  - Нажато `Start + A` на 1-м геймпаде (в логах появилось `DRIVER 1`).
  - Нажато `Start + B` на 2-м геймпаде (в логах появилось `DRIVER 2`).
- [ ] Выбрана программа из выпадающего списка.
- [ ] Нажата кнопка **«ГОТОВ (INIT)»** $\rightarrow$ Робот перешел в режим ожидания.
- [ ] По сигналу судьи нажата кнопка **«СТАРТ»** $\rightarrow$ Пошел матч!
