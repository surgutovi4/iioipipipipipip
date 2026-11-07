import os
import sys

# Обеспечиваем работу Pygame в headless-режиме на Raspberry Pi (SSH / служба без X11)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import json
import time
import math
import pygame
from typing import Optional, Dict, Any, Set


CALIBRATIONS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gamepad_calibrations.json')


def _load_calibrations() -> Dict[str, Any]:
    if not os.path.exists(CALIBRATIONS_FILE):
        return {}
    try:
        with open(CALIBRATIONS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


class Gamepad:
    BUTTON_MAP = {
        "a": 0, "cross": 0,
        "b": 1, "circle": 1,
        "x": 2, "square": 2,
        "y": 3, "triangle": 3,
        "lb": 4, "l1": 4,
        "rb": 5, "r1": 5,
        "back": 6, "select": 6, "share": 6,
        "start": 7, "options": 7,
        "guide": 8, "ps": 8,
        "left_stick_button": 9, "l3": 9,
        "right_stick_button": 10, "r3": 10,
    }

    def __init__(self, js: Optional[pygame.joystick.Joystick] = None, name_alias: str = "Gamepad"):
        self.js = js
        self.name_alias = name_alias
        self.deadzone = 0.0
        self.curve_exp = 1.0

        self._prev_buttons: Set[int] = set()
        self._current_buttons: Set[int] = set()
        self._prev_dpad = (0, 0)
        self._current_dpad = (0, 0)

        self.btn_map: Dict[str, int] = self.BUTTON_MAP.copy()
        self.is_xbox_bt: bool = False

        self.cal_axes: Dict[str, Any] = {}
        self.mapping: Dict[str, Any] = {}

        if self.js:
            self._init_joystick()

    def _init_joystick(self):
        if not self.js.get_init():
            self.js.init()

        name = self.js.get_name()
        guid = self.js.get_guid() if hasattr(self.js, 'get_guid') else name
        all_cals = _load_calibrations()
        cal = all_cals.get(guid) or all_cals.get(name)

        num_axes = self.js.get_numaxes()
        num_btns = self.js.get_numbuttons()
        name_lower = name.lower()

        default_mapping = {
            "left_x": {"axis": 0, "sign": 1},
            "left_y": {"axis": 1, "sign": -1},
            "right_x": {"axis": 2 if num_axes > 2 else 0, "sign": 1},
            "right_y": {"axis": 3 if num_axes > 3 else 1, "sign": -1},
            "lt": {"axis": 4 if num_axes > 4 else 2, "sign": 1},
            "rt": {"axis": 5 if num_axes > 5 else 3, "sign": 1},
        }

        # Базовая раскладка кнопок
        self.btn_map = self.BUTTON_MAP.copy()

        # Детекция геймпадов: Sony PlayStation vs Microsoft Xbox
        guid_lower = str(guid).lower()
        is_sony = any(k in name_lower for k in ('sony', 'ps4', 'ps5', 'playstation', 'dualsense', 'dualshock')) or ('4c05' in guid_lower)
        is_xbox = not is_sony and (any(k in name_lower for k in ('xbox', 'x-box', 'microsoft')) or ('5e04' in guid_lower))
        # На Linux Bluetooth (драйверы hid-generic / hid-microsoft) у геймпада обычно >= 12 кнопок (15..17)
        # и коды кнопок сдвинуты (BTN_C и BTN_Z): A=0, B=1, X=3, Y=4, LB=6, RB=7, Back=10, Start=11
        self.is_xbox_bt = bool(sys.platform.startswith('linux') and is_xbox and num_btns >= 12)

        if self.is_xbox_bt:
            print(f"[Gamepads] [OK] Обнаружен Xbox контроллер по Bluetooth на Linux ({name}, {num_btns} кнопок, {num_axes} осей).")
            # Для осей: RT=ось 4, LT=ось 5
            default_mapping["right_x"] = {"axis": 2, "sign": 1}
            default_mapping["right_y"] = {"axis": 3, "sign": -1}
            default_mapping["rt"] = {"axis": 4, "sign": 1}
            default_mapping["lt"] = {"axis": 5, "sign": 1}

            # Скорректированная раскладка кнопок
            self.btn_map.update({
                "a": 0, "cross": 0,
                "b": 1, "circle": 1,
                "x": 3, "square": 3,
                "y": 4, "triangle": 4,
                "lb": 6, "l1": 6,
                "rb": 7, "r1": 7,
                "back": 10, "select": 10, "share": 10,
                "start": 11, "options": 11,
                "guide": 12, "ps": 12,
                "left_stick_button": 13, "l3": 13,
                "right_stick_button": 14, "r3": 14,
            })
        elif sys.platform.startswith('linux') and is_xbox and num_axes >= 6:
            # Проводной режим (xpad): Axis 2 = LT, Axis 3 = Right X, Axis 4 = Right Y, Axis 5 = RT
            default_mapping["lt"] = {"axis": 2, "sign": 1}
            default_mapping["right_x"] = {"axis": 3, "sign": 1}
            default_mapping["right_y"] = {"axis": 4, "sign": -1}
            default_mapping["rt"] = {"axis": 5, "sign": 1}

        if cal:
            self.cal_axes = cal.get("axes", {})
            self.mapping = default_mapping.copy()
            loaded_mapping = cal.get("mapping", {})
            # Защита от поврежденной калибровки (например, если left_y ошибочно привязан к триггеру axis 5)
            rt_ax = loaded_mapping.get("rt", {}).get("axis")
            ly_ax = loaded_mapping.get("left_y", {}).get("axis")
            if ly_ax is not None and rt_ax is not None and ly_ax == rt_ax:
                print(f"[Gamepads] [!] Исправлен конфликт калибровки: left_y был привязан к триггеру (ось {ly_ax}). Сброшен на ось 1.")
                loaded_mapping["left_y"] = {"axis": 1, "sign": -1}
            self.mapping.update(loaded_mapping)
        else:
            self.mapping = default_mapping

    def set_deadzone(self, deadzone: float) -> 'Gamepad':
        self.deadzone = max(0.0, min(0.5, float(deadzone)))
        return self

    def set_curve(self, exponent: float = 1.0) -> 'Gamepad':
        self.curve_exp = max(1.0, min(3.0, float(exponent)))
        return self

    def _apply_math(self, val: float) -> float:
        if abs(val) < self.deadzone:
            return 0.0

        sign = 1.0 if val > 0 else -1.0
        normalized = (abs(val) - self.deadzone) / (1.0 - self.deadzone)
        normalized = max(0.0, min(1.0, normalized))

        if self.curve_exp != 1.0:
            normalized = math.pow(normalized, self.curve_exp)

        return sign * normalized

    def _get_axis_raw(self, axis_name: str) -> float:
        if not self.js:
            return 0.0
        try:
            m = self.mapping.get(axis_name)
            if not m:
                return 0.0
            idx = m["axis"]
            if idx >= self.js.get_numaxes():
                return 0.0
            raw = self.js.get_axis(idx) * m.get("sign", 1)

            cal = self.cal_axes.get(str(idx))
            if cal:
                center = cal.get("center", 0.0)
                min_v = cal.get("min", -1.0)
                max_v = cal.get("max", 1.0)
                v = raw - center
                if v > 0:
                    rng = max_v - center
                    raw = v / rng if rng > 0 else 0.0
                else:
                    rng = center - min_v
                    raw = v / rng if rng > 0 else 0.0

            return max(-1.0, min(1.0, raw))
        except Exception:
            return 0.0

    def update_events(self):
        if not self.js:
            return

        self._prev_buttons = self._current_buttons.copy()
        self._current_buttons = set()

        num_btns = self.js.get_numbuttons()
        for i in range(num_btns):
            try:
                if self.js.get_button(i):
                    self._current_buttons.add(i)
            except Exception:
                pass

        self._prev_dpad = self._current_dpad
        if self.js.get_numhats() > 0:
            try:
                self._current_dpad = self.js.get_hat(0)
            except Exception:
                self._current_dpad = (0, 0)
        else:
            # Fallback для геймпадов, где D-pad маппится как кнопки (например, 11..14)
            dx = 0
            dy = 0
            num_b = self.js.get_numbuttons()
            try:
                if num_b > 14:
                    if self.js.get_button(13): dx -= 1
                    if self.js.get_button(14): dx += 1
                    if self.js.get_button(11): dy += 1
                    if self.js.get_button(12): dy -= 1
            except Exception:
                pass
            self._current_dpad = (dx, dy)

    @property
    def left_stick_x(self) -> float:
        return self._apply_math(self._get_axis_raw("left_x"))

    @property
    def left_stick_y(self) -> float:
        return self._apply_math(self._get_axis_raw("left_y"))

    @property
    def right_stick_x(self) -> float:
        return self._apply_math(self._get_axis_raw("right_x"))

    @property
    def right_stick_y(self) -> float:
        return self._apply_math(self._get_axis_raw("right_y"))

    @property
    def left_trigger(self) -> float:
        val = self._get_axis_raw("lt")
        lt_m = self.mapping.get("lt")
        if lt_m and str(lt_m["axis"]) not in self.cal_axes:
            val = (val + 1.0) / 2.0
        val = max(0.0, min(1.0, val))
        return self._apply_math(val)

    @property
    def lt(self) -> float:
        return self.left_trigger

    @property
    def right_trigger(self) -> float:
        val = self._get_axis_raw("rt")
        rt_m = self.mapping.get("rt")
        if rt_m and str(rt_m["axis"]) not in self.cal_axes:
            val = (val + 1.0) / 2.0
        val = max(0.0, min(1.0, val))
        return self._apply_math(val)

    @property
    def rt(self) -> float:
        return self.right_trigger

    def _is_down(self, btn_id: int) -> bool:
        return btn_id in self._current_buttons

    def _was_just_pressed(self, btn_id: int) -> bool:
        return (btn_id in self._current_buttons) and (btn_id not in self._prev_buttons)

    @property
    def a(self) -> bool: return self._is_down(self.btn_map.get("a", 0))
    @property
    def b(self) -> bool: return self._is_down(self.btn_map.get("b", 1))
    @property
    def x(self) -> bool:
        # Кнопка X: на USB/Windows = 2, на Linux Bluetooth = 3
        return self._is_down(self.btn_map.get("x", 2)) or self._is_down(2) or (self.is_xbox_bt and self._is_down(3))
    @property
    def y(self) -> bool:
        # Кнопка Y: на USB/Windows = 3, на Linux Bluetooth = 4
        return self._is_down(self.btn_map.get("y", 3)) or (self.is_xbox_bt and self._is_down(4))
    @property
    def lb(self) -> bool:
        # Кнопка LB: на USB/Windows = 4, на Linux Bluetooth = 6
        return self._is_down(self.btn_map.get("lb", 4)) or (self.is_xbox_bt and self._is_down(6))
    @property
    def rb(self) -> bool:
        # Кнопка RB: на USB/Windows = 5, на Linux Bluetooth = 7
        return self._is_down(self.btn_map.get("rb", 5)) or (self.is_xbox_bt and self._is_down(7))
    @property
    def back(self) -> bool: return self._is_down(self.btn_map.get("back", 6))
    @property
    def start(self) -> bool: return self._is_down(self.btn_map.get("start", 7))

    # Псевдонимы PlayStation для кнопок
    @property
    def cross(self) -> bool: return self.a
    @property
    def circle(self) -> bool: return self.b
    @property
    def square(self) -> bool: return self.x
    @property
    def triangle(self) -> bool: return self.y
    @property
    def l1(self) -> bool: return self.lb
    @property
    def r1(self) -> bool: return self.rb

    @property
    def a_pressed(self) -> bool: return self._was_just_pressed(self.btn_map.get("a", 0))
    @property
    def b_pressed(self) -> bool: return self._was_just_pressed(self.btn_map.get("b", 1))
    @property
    def x_pressed(self) -> bool:
        return self._was_just_pressed(self.btn_map.get("x", 2)) or (self.is_xbox_bt and self._was_just_pressed(3))
    @property
    def y_pressed(self) -> bool:
        return self._was_just_pressed(self.btn_map.get("y", 3)) or (self.is_xbox_bt and self._was_just_pressed(4))
    @property
    def lb_pressed(self) -> bool:
        return self._was_just_pressed(self.btn_map.get("lb", 4)) or (self.is_xbox_bt and self._was_just_pressed(6))
    @property
    def rb_pressed(self) -> bool:
        return self._was_just_pressed(self.btn_map.get("rb", 5)) or (self.is_xbox_bt and self._was_just_pressed(7))
    @property
    def back_pressed(self) -> bool: return self._was_just_pressed(self.btn_map.get("back", 6))
    @property
    def start_pressed(self) -> bool: return self._was_just_pressed(self.btn_map.get("start", 7))

    # Псевдонимы PlayStation для нажатий (just pressed)
    @property
    def cross_pressed(self) -> bool: return self.a_pressed
    @property
    def circle_pressed(self) -> bool: return self.b_pressed
    @property
    def square_pressed(self) -> bool: return self.x_pressed
    @property
    def triangle_pressed(self) -> bool: return self.y_pressed
    @property
    def l1_pressed(self) -> bool: return self.lb_pressed
    @property
    def r1_pressed(self) -> bool: return self.rb_pressed

    @property
    def dpad_up(self) -> bool: return self._current_dpad[1] == 1
    @property
    def dpad_down(self) -> bool: return self._current_dpad[1] == -1
    @property
    def dpad_left(self) -> bool: return self._current_dpad[0] == -1
    @property
    def dpad_right(self) -> bool: return self._current_dpad[0] == 1

    @property
    def dpad_up_pressed(self) -> bool:
        return (self._current_dpad[1] == 1) and (self._prev_dpad[1] != 1)

    @property
    def dpad_down_pressed(self) -> bool:
        return (self._current_dpad[1] == -1) and (self._prev_dpad[1] != -1)

    @property
    def dpad_left_pressed(self) -> bool:
        return (self._current_dpad[0] == -1) and (self._prev_dpad[0] != -1)

    @property
    def dpad_right_pressed(self) -> bool:
        return (self._current_dpad[0] == 1) and (self._prev_dpad[0] != 1)

    def was_pressed(self, button_name: str) -> bool:
        b_lower = button_name.lower()
        if b_lower in ("a", "cross"): return self.a_pressed
        if b_lower in ("b", "circle"): return self.b_pressed
        if b_lower in ("x", "square"): return self.x_pressed
        if b_lower in ("y", "triangle"): return self.y_pressed
        if b_lower in ("lb", "l1"): return self.lb_pressed
        if b_lower in ("rb", "r1"): return self.rb_pressed
        if b_lower in ("back", "select", "share"): return self.back_pressed
        if b_lower in ("start", "options"): return self.start_pressed
        if b_lower in self.btn_map:
            return self._was_just_pressed(self.btn_map[b_lower])
        if b_lower in self.BUTTON_MAP:
            return self._was_just_pressed(self.BUTTON_MAP[b_lower])
        if b_lower == "dpad_up": return self.dpad_up_pressed
        if b_lower == "dpad_down": return self.dpad_down_pressed
        if b_lower == "dpad_left": return self.dpad_left_pressed
        if b_lower == "dpad_right": return self.dpad_right_pressed
        return False

    def is_connected(self) -> bool:
        return self.js is not None

    def get_name(self) -> str:
        return self.js.get_name() if self.js else "Не подключен"


class DummyGamepad(Gamepad):
    def __init__(self):
        super().__init__(None, "Заглушка")


class GamepadsManager:
    START_BTNS = [6, 7, 8, 9, 10, 11]  # Back, Start, Guide/PS, L3, R3, etc.
    A_BTNS = [0]
    B_BTNS = [1]

    def __init__(self):
        try:
            if not pygame.get_init():
                pygame.init()
            if not pygame.joystick.get_init():
                pygame.joystick.init()
        except Exception as e:
            print(f"[Gamepads] [!] Ошибка инициализации Pygame: {e}")

        self._dummy = DummyGamepad()
        self._driver1: Optional[Gamepad] = None
        self._driver2: Optional[Gamepad] = None

        self._d1_js_raw = None
        self._d2_js_raw = None

        self.update()

    def update(self):
        try:
            pygame.event.pump()
        except Exception:
            pass

        count = pygame.joystick.get_count() if pygame.joystick.get_init() else 0

        # Опрос всех подключенных джойстиков
        for i in range(count):
            try:
                js = pygame.joystick.Joystick(i)
                if not js.get_init():
                    js.init()

                num_b = js.get_numbuttons()
                is_start = any(js.get_button(b) for b in self.START_BTNS if b < num_b)
                is_a = any(js.get_button(b) for b in self.A_BTNS if b < num_b)
                is_b = any(js.get_button(b) for b in self.B_BTNS if b < num_b)

                if is_start and is_a:
                    if self._d1_js_raw != js:
                        self._d1_js_raw = js
                        self._driver1 = Gamepad(js, "Driver 1")
                        if self._d2_js_raw == js:
                            self._d2_js_raw = None
                            self._driver2 = None
                        print(f"[Gamepads] [>>>] Назначен DRIVER 1: {js.get_name()} (порт {i})")

                elif is_start and is_b:
                    if self._d2_js_raw != js:
                        self._d2_js_raw = js
                        self._driver2 = Gamepad(js, "Driver 2")
                        if self._d1_js_raw == js:
                            self._d1_js_raw = None
                            self._driver1 = None
                        print(f"[Gamepads] [>>>] Назначен DRIVER 2: {js.get_name()} (порт {i})")

            except Exception:
                continue

        # Если Driver 1 еще не назначен, но джойстик подключен — назначаем первый доступный
        if self._driver1 is None and count >= 1:
            try:
                js0 = pygame.joystick.Joystick(0)
                if not js0.get_init():
                    js0.init()
                self._d1_js_raw = js0
                self._driver1 = Gamepad(js0, "Driver 1 (Auto)")
                print(f"[Gamepads] [OK] Обнаружен геймпад: {js0.get_name()} -> назначен как Driver 1")
            except Exception:
                pass

        if self._driver1:
            self._driver1.update_events()
        if self._driver2:
            self._driver2.update_events()

    @property
    def driver1(self) -> Gamepad:
        if self._driver1 and self._driver1.is_connected():
            return self._driver1
        # Попытка найти и назначить джойстик
        self.update()
        if self._driver1 and self._driver1.is_connected():
            return self._driver1
        return self._dummy

    @property
    def driver2(self) -> Gamepad:
        return self._driver2 if (self._driver2 and self._driver2.is_connected()) else self._dummy

    def is_driver1_ready(self) -> bool:
        return self._driver1 is not None

    def is_driver2_ready(self) -> bool:
        return self._driver2 is not None
