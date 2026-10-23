import tkinter as tk
from tkinter import ttk, messagebox
import socket
import json
import os
import sys
import threading
import time

import subprocess

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

try:
    import pygame
    HAS_PYGAME = True
except ImportError:
    HAS_PYGAME = False

_LIB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

try:
    from calibrate import CalibratedJoystick
except Exception:
    CalibratedJoystick = None

CONF_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'network_conf.json')


def check_vpn_active():
    if os.name != 'nt':
        return False
    try:
        res = subprocess.run(["route", "print"], capture_output=True, timeout=1)
        out = res.stdout.decode('cp866', errors='ignore').lower()
        if any(x in out for x in ['sing-tun', 'tap-windows', 'wireguard', 'wintun']):
            return True
    except Exception:
        pass
    return False


def load_conf():
    if not os.path.exists(CONF_FILE):
        return {"robot_ip": "192.168.4.1", "port": 65432}
    try:
        with open(CONF_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {"robot_ip": "192.168.4.1", "port": 65432}


def save_conf(data):
    try:
        with open(CONF_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"[QuickDS] Ошибка сохранения конфига: {e}")


class QuickDriverStation:
    def __init__(self, root):
        self.root = root
        self.root.title("⚡ Quick Driver Station (2 Мотора) — Eternity Hub")
        self.root.geometry("740x680")
        self.root.minsize(700, 640)
        self.root.configure(bg="#0c1017")

        self.conf = load_conf()
        self.robot_ip = self.conf.get("robot_ip", "10.42.0.1")
        self.port = int(self.conf.get("port", 65432))

        self.is_connected = False
        self.ping_ms = 0
        self.running = True
        self.last_error_type = "UNKNOWN"
        self.last_error_msg = ""
        self.local_server_proc = None
        self.vpn_detected = check_vpn_active()

        # Состояние 4 моторов меканум-шасси (-1.0 .. 1.0)
        self.m0_target = 0.0  # FL (Левый перед)
        self.m1_target = 0.0  # BL (Левый зад)
        self.m2_target = 0.0  # FR (Правый перед)
        self.m3_target = 0.0  # BR (Правый зад)
        self.max_speed = 0.65 # 65% безопасный дефолт

        # Инверсии моторов (по умолчанию как в teleop_mecanum)
        self.invert_m0 = tk.BooleanVar(value=False)
        self.invert_m1 = tk.BooleanVar(value=False)
        self.invert_m2 = tk.BooleanVar(value=True)  # Правые моторы обычно развернуты
        self.invert_m3 = tk.BooleanVar(value=True)

        # Клавиатура: отслеживание зажатых клавиш
        self.pressed_keys = set()

        # Геймпад
        self.joystick = None
        self.cal_joystick = None
        self.joystick_name = "Не подключен"
        if HAS_PYGAME:
            try:
                pygame.init()
                pygame.joystick.init()
                self._check_joystick()
            except Exception as e:
                print(f"[Pygame] Ошибка инициализации джойстика: {e}")

        # Потокобезопасная очередь команд
        self.cmd_lock = threading.Lock()

        self._build_ui()
        self._bind_keys()

        # Фоновые потоки связи
        self.sender_thread = threading.Thread(target=self._network_sender_loop, daemon=True)
        self.sender_thread.start()

        self.hb_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self.hb_thread.start()

        # Цикл опроса джойстика и UI
        self.root.after(25, self._game_loop)

    def _check_joystick(self):
        if not HAS_PYGAME:
            return
        count = pygame.joystick.get_count()
        if count > 0:
            self.joystick = pygame.joystick.Joystick(0)
            self.joystick.init()
            self.joystick_name = self.joystick.get_name()
            if CalibratedJoystick:
                try:
                    self.cal_joystick = CalibratedJoystick(self.joystick)
                    print(f"[QuickDS] Загружена калибровка для: {self.joystick_name}")
                except Exception as e:
                    print(f"[QuickDS] Ошибка загрузки калибровки: {e}")
                    self.cal_joystick = None
            else:
                self.cal_joystick = None
        else:
            self.joystick = None
            self.cal_joystick = None
            self.joystick_name = "Не найден (управляйте WASD)"

    def _build_ui(self):
        # Палитра
        bg = "#0c1017"
        card = "#161d2a"
        border = "#263447"
        accent = "#0284c7"
        accent_light = "#38bdf8"
        green = "#10b981"
        red = "#ef4444"
        text = "#f1f5f9"
        muted = "#94a3b8"

        # --- ХЕДЕР: Сеть, Быстрый выбор и Статус ---
        header = tk.Frame(self.root, bg=card, bd=1, relief="ridge", padx=12, pady=8)
        header.pack(fill="x", padx=10, pady=(10, 4))

        # Ряд 1: Ввод IP, Порта и Бейдж статуса
        row1 = tk.Frame(header, bg=card)
        row1.pack(fill="x")

        tk.Label(row1, text="IP Робота:", bg=card, fg=muted, font=("Segoe UI", 9, "bold")).pack(side="left")
        self.ip_entry = tk.Entry(row1, width=14, font=("Consolas", 10), bg="#0d1420", fg=text,
                                 insertbackground="white", relief="solid", bd=1)
        self.ip_entry.insert(0, self.robot_ip)
        self.ip_entry.pack(side="left", padx=(4, 10))

        tk.Label(row1, text="Порт:", bg=card, fg=muted, font=("Segoe UI", 9, "bold")).pack(side="left")
        self.port_entry = tk.Entry(row1, width=6, font=("Consolas", 10), bg="#0d1420", fg=text,
                                   insertbackground="white", relief="solid", bd=1)
        self.port_entry.insert(0, str(self.port))
        self.port_entry.pack(side="left", padx=(4, 10))

        btn_save = tk.Button(row1, text="Применить", bg=accent, fg="white", activebackground=accent_light,
                             font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=2,
                             command=self._apply_network_settings)
        btn_save.pack(side="left", padx=(0, 10))

        self.lbl_status = tk.Label(row1, text="● НЕТ СВЯЗИ", bg="#450a0a", fg=red,
                                   font=("Segoe UI", 9, "bold"), padx=10, pady=4, relief="flat")
        self.lbl_status.pack(side="right")

        # Ряд 2: Быстрый выбор IP и Действия
        row2 = tk.Frame(header, bg=card)
        row2.pack(fill="x", pady=(6, 2))

        tk.Label(row2, text="Быстрый IP:", bg=card, fg=muted, font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 4))

        tk.Button(row2, text="10.42.0.1 (Hotspot)", bg="#1e293b", fg=text, font=("Segoe UI", 8),
                  relief="flat", padx=6, pady=1, command=lambda: self._set_quick_ip("10.42.0.1")).pack(side="left", padx=2)
        tk.Button(row2, text="192.168.4.1 (AP)", bg="#1e293b", fg=text, font=("Segoe UI", 8),
                  relief="flat", padx=6, pady=1, command=lambda: self._set_quick_ip("192.168.4.1")).pack(side="left", padx=2)
        tk.Button(row2, text="127.0.0.1 (ПК Тест)", bg="#1e293b", fg=text, font=("Segoe UI", 8),
                  relief="flat", padx=6, pady=1, command=lambda: self._set_quick_ip("127.0.0.1")).pack(side="left", padx=2)

        tk.Button(row2, text="📡 Пинг", bg="#334155", fg=text, font=("Segoe UI", 8, "bold"),
                  relief="flat", padx=8, pady=1, command=self._ping_action).pack(side="right", padx=(4, 0))
        tk.Button(row2, text="💻 Локальный сервер", bg="#0369a1", fg="white", font=("Segoe UI", 8, "bold"),
                  relief="flat", padx=8, pady=1, command=self._start_local_server).pack(side="right", padx=(4, 0))
        tk.Button(row2, text="⚡ Запустить на роботе (SSH)", bg="#b45309", fg="white", font=("Segoe UI", 8, "bold"),
                  relief="flat", padx=8, pady=1, command=self._start_remote_server_ssh).pack(side="right", padx=(4, 0))

        # Ряд 3: Подсказка и Предупреждение о VPN
        row3 = tk.Frame(header, bg=card)
        row3.pack(fill="x", pady=(4, 0))

        self.lbl_hint_status = tk.Label(row3, text="Инициализация подключения...", bg=card, fg=muted,
                                        font=("Segoe UI", 8), anchor="w")
        self.lbl_hint_status.pack(side="left", fill="x", expand=True)

        if self.vpn_detected:
            lbl_vpn = tk.Label(row3, text="⚠️ Замечен VPN/TUN. Если связь не идет — отключите VPN!",
                               bg=card, fg="#fbbf24", font=("Segoe UI", 8, "bold"))
            lbl_vpn.pack(side="right")

        # --- АВАРИЙНЫЙ СТОП ---
        btn_estop = tk.Button(self.root, text="🛑 ЭКСТРЕННЫЙ СТОП ВСЕХ МОТОРОВ (ПРОБЕЛ)",
                              bg="#b91c1c", fg="white", activebackground="#dc2626", activeforeground="white",
                              font=("Segoe UI", 12, "bold"), relief="flat", pady=8,
                              command=self.emergency_stop)
        btn_estop.pack(fill="x", padx=10, pady=4)

        # --- ЦЕНТРАЛЬНАЯ ЧАСТЬ: Вкладки режимов ---
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=10, pady=5)

        # Стиль для Notebook
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("TNotebook", background=bg, borderwidth=0)
        style.configure("TNotebook.Tab", background=card, foreground=text, padding=[16, 6], font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", accent)], foreground=[("selected", "#ffffff")])

        # TAB 1: Клавиатура (WASD)
        tab_kb = tk.Frame(notebook, bg=bg, padx=15, pady=15)
        notebook.add(tab_kb, text="  ⌨️ КЛАВИАТУРА (WASD)  ")
        self._build_keyboard_tab(tab_kb)

        # TAB 2: Геймпад
        tab_gp = tk.Frame(notebook, bg=bg, padx=15, pady=15)
        notebook.add(tab_gp, text="  🎮 ГЕЙМПАД НА ПК  ")
        self._build_gamepad_tab(tab_gp)

        # TAB 3: Ручные ползунки (Тест моторов)
        tab_sliders = tk.Frame(notebook, bg=bg, padx=15, pady=15)
        notebook.add(tab_sliders, text="  🎚️ РУЧНОЙ ТЕСТ МОТОРОВ  ")
        self._build_sliders_tab(tab_sliders)

        # --- ПОДВАЛ: Индикаторы и OpMode команды ---
        footer = tk.Frame(self.root, bg=card, padx=12, pady=8, bd=1, relief="ridge")
        footer.pack(fill="x", padx=10, pady=(4, 10))

        # Левая часть: Мощности моторов
        self.lbl_motor_out = tk.Label(
            footer, text="FL(0): 0% | BL(1): 0% | FR(2): 0% | BR(3): 0%",
            bg=card, fg=accent_light, font=("Consolas", 10, "bold")
        )
        self.lbl_motor_out.pack(side="left")

        # Правая часть: Запуск OpMode на роботе и прямое управление
        btn_stop_op = tk.Button(footer, text="⏹ Stop OpMode (Прямое управление)", bg="#b91c1c", fg="white",
                                font=("Segoe UI", 8, "bold"), relief="flat", padx=8, pady=3,
                                command=self._send_opmode_stop)
        btn_stop_op.pack(side="right", padx=(5, 0))

        btn_run_mecanum = tk.Button(footer, text="▶ Run teleop_mecanum.py", bg="#15803d", fg=text,
                                    font=("Segoe UI", 8, "bold"), relief="flat", padx=8, pady=3,
                                    command=self._send_opmode_run_mecanum)
        btn_run_mecanum.pack(side="right", padx=(5, 0))

        btn_run_op = tk.Button(footer, text="▶ Run 2M", bg="#334155", fg=text,
                               font=("Segoe UI", 8), relief="flat", padx=6, pady=3,
                               command=self._send_opmode_run_2m)
        btn_run_op.pack(side="right")

    def _build_keyboard_tab(self, parent):
        card = "#161d2a"
        text = "#f1f5f9"
        muted = "#94a3b8"
        accent = "#0284c7"

        # Инструкция
        lbl_hint = tk.Label(
            parent,
            text="Управление кликом по клавишам или зажатием W / A / S / D на клавиатуре ноутбука:\n"
                 "W / ↑ — Вперед   |   S / ↓ — Назад   |   A / ← — Разворот влево   |   D / → — Разворот вправо\n"
                 "Пробел — Мгновенная остановка в нейтраль (0%)",
            bg=parent["bg"], fg=muted, font=("Segoe UI", 9), justify="center"
        )
        lbl_hint.pack(pady=(0, 15))

        # Визуальная клавиатурная панель
        kb_box = tk.Frame(parent, bg=parent["bg"])
        kb_box.pack(pady=10)

        row1 = tk.Frame(kb_box, bg=parent["bg"])
        row1.pack()
        self.btn_w = tk.Label(row1, text="W\nВперед", bg=card, fg=text, width=8, height=3,
                              relief="solid", bd=2, font=("Segoe UI", 10, "bold"))
        self.btn_w.pack(pady=4)

        row2 = tk.Frame(kb_box, bg=parent["bg"])
        row2.pack()
        self.btn_a = tk.Label(row2, text="A\nВлево", bg=card, fg=text, width=8, height=3,
                              relief="solid", bd=2, font=("Segoe UI", 10, "bold"))
        self.btn_a.pack(side="left", padx=4)

        self.btn_s = tk.Label(row2, text="S\nНазад", bg=card, fg=text, width=8, height=3,
                              relief="solid", bd=2, font=("Segoe UI", 10, "bold"))
        self.btn_s.pack(side="left", padx=4)

        self.btn_d = tk.Label(row2, text="D\nВправо", bg=card, fg=text, width=8, height=3,
                              relief="solid", bd=2, font=("Segoe UI", 10, "bold"))
        self.btn_d.pack(side="left", padx=4)

        # Настройки скорости и инверсий
        ctrl_frame = tk.Frame(parent, bg=card, padx=15, pady=10, relief="solid", bd=1)
        ctrl_frame.pack(fill="x", pady=(20, 0))

        tk.Label(ctrl_frame, text="Ограничитель скорости:", bg=card, fg=text,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 10))

        self.speed_slider = tk.Scale(ctrl_frame, from_=10, to=100, orient="horizontal",
                                     bg=card, fg=text, highlightthickness=0, length=200,
                                     command=self._on_speed_scale_change)
        self.speed_slider.set(int(self.max_speed * 100))
        self.speed_slider.pack(side="left", padx=(0, 20))

        tk.Checkbutton(ctrl_frame, text="Inv M0 (FL)", variable=self.invert_m0,
                       bg=card, fg=text, selectcolor="#0d1420", activebackground=card,
                       font=("Segoe UI", 8)).pack(side="left", padx=2)

        tk.Checkbutton(ctrl_frame, text="Inv M1 (BL)", variable=self.invert_m1,
                       bg=card, fg=text, selectcolor="#0d1420", activebackground=card,
                       font=("Segoe UI", 8)).pack(side="left", padx=2)

        tk.Checkbutton(ctrl_frame, text="Inv M2 (FR)", variable=self.invert_m2,
                       bg=card, fg=text, selectcolor="#0d1420", activebackground=card,
                       font=("Segoe UI", 8)).pack(side="left", padx=2)

        tk.Checkbutton(ctrl_frame, text="Inv M3 (BR)", variable=self.invert_m3,
                       bg=card, fg=text, selectcolor="#0d1420", activebackground=card,
                       font=("Segoe UI", 8)).pack(side="left", padx=2)

    def _build_gamepad_tab(self, parent):
        card = "#161d2a"
        text = "#f1f5f9"
        muted = "#94a3b8"

        self.lbl_gp_name = tk.Label(
            parent, text=f"Геймпад: {self.joystick_name}",
            bg=parent["bg"], fg="#38bdf8", font=("Segoe UI", 11, "bold")
        )
        self.lbl_gp_name.pack(pady=(0, 10))

        btn_refresh = tk.Button(parent, text="🔄 Переподключить геймпад", bg="#334155", fg=text,
                                font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=4,
                                command=self._check_joystick)
        btn_refresh.pack(pady=(0, 15))

        info_box = tk.Label(
            parent,
            text="Раскладка управления с геймпада (Аркадный режим):\n\n"
                 "• Левый стик (Y): Газ Вперед / Назад\n"
                 "• Правый стик (X): Руль Влево / Вправо\n"
                 "• Кнопка B или Start: Экстренная остановка\n"
                 "• Правый курок (RT): Турбо-ускорение до 100%\n\n"
                 "Работает с любым геймпадом: Xbox, DualShock/DualSense, Logitech, Defender, Trust.",
            bg=card, fg=text, font=("Segoe UI", 10), justify="left", padx=20, pady=15, relief="solid", bd=1
        )
        info_box.pack(fill="x", pady=10)

        self.lbl_gp_axes = tk.Label(
            parent, text="Оси: Стик Y = 0.00 | Стик X = 0.00",
            bg=parent["bg"], fg=muted, font=("Consolas", 10)
        )
        self.lbl_gp_axes.pack(pady=10)

    def _build_sliders_tab(self, parent):
        card = "#161d2a"
        text = "#f1f5f9"
        accent = "#0284c7"

        tk.Label(
            parent,
            text="Прямое тестирование каждого мотора по отдельности (удобно для проверки пинов и направления):",
            bg=parent["bg"], fg="#94a3b8", font=("Segoe UI", 9)
        ) .pack(pady=(0, 15))

        # Мотор 0
        box0 = tk.Frame(parent, bg=card, padx=15, pady=10, relief="solid", bd=1)
        box0.pack(fill="x", pady=5)
        tk.Label(box0, text="МОТОР 0 (DC1 / Пин D2 Arduino Mega)", bg=card, fg="#38bdf8",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")

        row0 = tk.Frame(box0, bg=card)
        row0.pack(fill="x", pady=6)
        tk.Button(row0, text="-30%", bg="#334155", fg=text, font=("Segoe UI", 9),
                  command=lambda: self.slider_m0.set(-0.3)).pack(side="left", padx=2)
        tk.Button(row0, text="СТОП (0)", bg="#b91c1c", fg=text, font=("Segoe UI", 9, "bold"),
                  command=lambda: self.slider_m0.set(0.0)).pack(side="left", padx=4)
        tk.Button(row0, text="+30%", bg="#334155", fg=text, font=("Segoe UI", 9),
                  command=lambda: self.slider_m0.set(0.3)).pack(side="left", padx=2)

        self.slider_m0 = tk.Scale(row0, from_=-1.0, to=1.0, resolution=0.05, orient="horizontal",
                                  bg=card, fg=text, highlightthickness=0, length=320,
                                  command=self._on_slider_manual)
        self.slider_m0.set(0.0)
        self.slider_m0.pack(side="right", fill="x", expand=True, padx=10)

        # Мотор 1
        box1 = tk.Frame(parent, bg=card, padx=15, pady=10, relief="solid", bd=1)
        box1.pack(fill="x", pady=10)
        tk.Label(box1, text="МОТОР 1 (DC2 / Пин D3 Arduino Mega)", bg=card, fg="#38bdf8",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")

        row1 = tk.Frame(box1, bg=card)
        row1.pack(fill="x", pady=6)
        tk.Button(row1, text="-30%", bg="#334155", fg=text, font=("Segoe UI", 9),
                  command=lambda: self.slider_m1.set(-0.3)).pack(side="left", padx=2)
        tk.Button(row1, text="СТОП (0)", bg="#b91c1c", fg=text, font=("Segoe UI", 9, "bold"),
                  command=lambda: self.slider_m1.set(0.0)).pack(side="left", padx=4)
        tk.Button(row1, text="+30%", bg="#334155", fg=text, font=("Segoe UI", 9),
                  command=lambda: self.slider_m1.set(0.3)).pack(side="left", padx=2)

        self.slider_m1 = tk.Scale(row1, from_=-1.0, to=1.0, resolution=0.05, orient="horizontal",
                                  bg=card, fg=text, highlightthickness=0, length=320,
                                  command=self._on_slider_manual)
        self.slider_m1.set(0.0)
        self.slider_m1.pack(side="right", fill="x", expand=True, padx=10)

        # Групповые тесты
        btn_box = tk.Frame(parent, bg=parent["bg"])
        btn_box.pack(fill="x", pady=15)

        tk.Button(btn_box, text="Вперед оба 30%", bg="#15803d", fg=text, font=("Segoe UI", 9, "bold"),
                  padx=12, pady=6, relief="flat",
                  command=lambda: self._set_both(0.3)).pack(side="left", padx=5)

        tk.Button(btn_box, text="Назад оба 30%", bg="#b45309", fg=text, font=("Segoe UI", 9, "bold"),
                  padx=12, pady=6, relief="flat",
                  command=lambda: self._set_both(-0.3)).pack(side="left", padx=5)

        tk.Button(btn_box, text="Разворот на месте влево", bg="#334155", fg=text, font=("Segoe UI", 9),
                  padx=10, pady=6, relief="flat",
                  command=lambda: self._set_tank(-0.3, 0.3)).pack(side="left", padx=5)

        tk.Button(btn_box, text="Разворот на месте вправо", bg="#334155", fg=text, font=("Segoe UI", 9),
                  padx=10, pady=6, relief="flat",
                  command=lambda: self._set_tank(0.3, -0.3)).pack(side="left", padx=5)

    def _set_both(self, pwr):
        self.slider_m0.set(pwr)
        self.slider_m1.set(pwr)
        self._on_slider_manual()

    def _set_tank(self, left, right):
        self.slider_m0.set(left)
        self.slider_m1.set(right)
        self._on_slider_manual()

    def _on_slider_manual(self, _=None):
        m0 = float(self.slider_m0.get())
        m1 = float(self.slider_m1.get())
        self._set_targets(m0, m1)

    def _bind_keys(self):
        self.root.bind_all("<KeyPress>", self._on_key_down)
        self.root.bind_all("<KeyRelease>", self._on_key_up)

    def _on_key_down(self, event):
        # Игнорировать ввод, если курсор в полях ввода IP/порта
        if event.widget in (self.ip_entry, self.port_entry):
            return

        key = event.keysym.lower()
        if key in ("w", "up"):
            self.pressed_keys.add("w")
            self.btn_w.config(bg="#0284c7")
        elif key in ("s", "down"):
            self.pressed_keys.add("s")
            self.btn_s.config(bg="#0284c7")
        elif key in ("a", "left"):
            self.pressed_keys.add("a")
            self.btn_a.config(bg="#0284c7")
        elif key in ("d", "right"):
            self.pressed_keys.add("d")
            self.btn_d.config(bg="#0284c7")
        elif key == "space":
            self.emergency_stop()
            return

        self._update_keyboard_drive()

    def _on_key_up(self, event):
        if event.widget in (self.ip_entry, self.port_entry):
            return

        key = event.keysym.lower()
        if key in ("w", "up"):
            self.pressed_keys.discard("w")
            self.btn_w.config(bg="#161d2a")
        elif key in ("s", "down"):
            self.pressed_keys.discard("s")
            self.btn_s.config(bg="#161d2a")
        elif key in ("a", "left"):
            self.pressed_keys.discard("a")
            self.btn_a.config(bg="#161d2a")
        elif key in ("d", "right"):
            self.pressed_keys.discard("d")
            self.btn_d.config(bg="#161d2a")

        self._update_keyboard_drive()

    def _update_keyboard_drive(self):
        throttle = 0.0
        strafe = 0.0
        turn = 0.0

        if "w" in self.pressed_keys:
            throttle += 1.0
        if "s" in self.pressed_keys:
            throttle -= 1.0
        if "d" in self.pressed_keys:
            strafe += 1.0
        if "a" in self.pressed_keys:
            strafe -= 1.0
        if "e" in self.pressed_keys:
            turn += 0.8
        if "q" in self.pressed_keys:
            turn -= 0.8

        # Меканум кинематика (FL=0, BL=1, FR=2, BR=3):
        fl = throttle + strafe + turn
        bl = throttle - strafe + turn
        fr = throttle - strafe - turn
        br = throttle + strafe - turn

        max_m = max(abs(fl), abs(bl), abs(fr), abs(br), 1.0)
        fl = (fl / max_m) * self.max_speed
        bl = (bl / max_m) * self.max_speed
        fr = (fr / max_m) * self.max_speed
        br = (br / max_m) * self.max_speed

        self._set_targets(fl, bl, fr, br)

    def _on_speed_scale_change(self, val):
        self.max_speed = float(val) / 100.0
        self._update_keyboard_drive()

    def _set_targets(self, m0, m1, m2=0.0, m3=0.0):
        with self.cmd_lock:
            # Применение инверсий
            inv0 = -1.0 if self.invert_m0.get() else 1.0
            inv1 = -1.0 if self.invert_m1.get() else 1.0
            inv2 = -1.0 if self.invert_m2.get() else 1.0
            inv3 = -1.0 if self.invert_m3.get() else 1.0
            self.m0_target = max(-1.0, min(1.0, m0 * inv0))
            self.m1_target = max(-1.0, min(1.0, m1 * inv1))
            self.m2_target = max(-1.0, min(1.0, m2 * inv2))
            self.m3_target = max(-1.0, min(1.0, m3 * inv3))

    def emergency_stop(self):
        self.pressed_keys.clear()
        self.btn_w.config(bg="#161d2a")
        self.btn_s.config(bg="#161d2a")
        self.btn_a.config(bg="#161d2a")
        self.btn_d.config(bg="#161d2a")
        if hasattr(self, 'slider_m0'):
            self.slider_m0.set(0.0)
            self.slider_m1.set(0.0)

        with self.cmd_lock:
            self.m0_target = 0.0
            self.m1_target = 0.0
            self.m2_target = 0.0
            self.m3_target = 0.0

        threading.Thread(target=self._send_raw_command, args=("STOP",), daemon=True).start()

    def _set_quick_ip(self, ip: str):
        self.ip_entry.delete(0, tk.END)
        self.ip_entry.insert(0, ip)
        self._apply_network_settings(silent=True)

    def _ping_action(self):
        ip = self.robot_ip
        def _task():
            self.root.after(0, lambda: self.lbl_hint_status.config(
                text=f"📡 Отправка пинга на {ip}...", fg="#38bdf8"
            ))
            try:
                cmd = ["ping", "-n", "1", "-w", "1000", ip] if os.name == 'nt' else ["ping", "-c", "1", "-W", "1", ip]
                res = subprocess.run(cmd, capture_output=True)
                out = res.stdout.decode('cp866' if os.name == 'nt' else 'utf-8', errors='ignore')
                if "TTL=" in out.upper():
                    self.root.after(0, lambda: self.lbl_hint_status.config(
                        text=f"📡 Пинг до {ip}: УСПЕШНО! (Хост в сети)", fg="#10b981"
                    ))
                else:
                    self.root.after(0, lambda: self.lbl_hint_status.config(
                        text=f"❌ Пинг до {ip}: НЕТ ОТВЕТА! Проверьте Wi-Fi подключение.", fg="#ef4444"
                    ))
            except Exception as e:
                self.root.after(0, lambda: self.lbl_hint_status.config(
                    text=f"Ошибка пинга: {e}", fg="#ef4444"
                ))
        threading.Thread(target=_task, daemon=True).start()

    def _start_remote_server_ssh(self):
        ip = self.robot_ip
        # Открываем видимую консоль, чтобы при необходимости можно было ввести пароль от SSH,
        # и перед стартом принудительно освобождаем порт 65432 от старых зависших демонов!
        cmd = (
            f'start cmd /c "title 🚀 Запуск Control Hub на роботе ({ip}) && '
            f'echo ======================================================== && '
            f'echo  Подключение к ftc@{ip} по SSH... && '
            f'echo  (Если потребуется, введите пароль пользователя ftc) && '
            f'echo ======================================================== && '
            f'echo. && '
            f'ssh -o StrictHostKeyChecking=accept-new ftc@{ip} '
            f'\"sudo fuser -k -9 65432/tcp 2>/dev/null; fuser -k -9 65432/tcp 2>/dev/null; pkill -9 -f chn.py 2>/dev/null; nohup python3 /home/ftc/eternity/hub/chn.py </dev/null >/home/ftc/eternity/hub.log 2>&1 & sleep 1; pgrep -f chn.py && echo. && echo [OK] Сервер Control Hub запущен на порту 65432! || echo. && echo [ERR] Не удалось запустить сервер!\" && '
            f'timeout /t 3"'
        )
        try:
            subprocess.Popen(cmd, shell=True)
            self.lbl_hint_status.config(
                text=f"⚡ Запущен запуск по SSH на {ip} (введите пароль в открывшемся окне, если требуется)...", fg="#38bdf8"
            )
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось открыть окно SSH: {e}")

    def _start_local_server(self):
        hub_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'hub', 'chn.py')
        if not os.path.exists(hub_path):
            messagebox.showerror("Ошибка", f"Файл {hub_path} не найден!")
            return
        if self.local_server_proc and self.local_server_proc.poll() is None:
            self._set_quick_ip("127.0.0.1")
            messagebox.showinfo("Инфо", "Локальный сервер уже запущен на 127.0.0.1:65432!")
            return
        try:
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            self.local_server_proc = subprocess.Popen(
                [sys.executable, hub_path, "teleop_2m.py"],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            time.sleep(0.4)
            self._set_quick_ip("127.0.0.1")
            self.lbl_hint_status.config(
                text="💻 Локальный сервер запущен на 127.0.0.1:65432 (ПК Тест)", fg="#10b981"
            )
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось запустить локальный сервер: {e}")

    def _apply_network_settings(self, silent=False):
        new_ip = self.ip_entry.get().strip()
        new_port = self.port_entry.get().strip()
        if new_ip and new_port.isdigit():
            self.robot_ip = new_ip
            self.port = int(new_port)
            save_conf({"robot_ip": self.robot_ip, "port": self.port})
            if not silent:
                messagebox.showinfo("Настройки сети", f"Сохранено: {self.robot_ip}:{self.port}")
        else:
            if not silent:
                messagebox.showerror("Ошибка", "Укажите корректный IP и числовой порт.")

    def _game_loop(self):
        # Опрос геймпада, если подключен
        if HAS_PYGAME and self.joystick:
            try:
                pygame.event.pump()
                if getattr(self, 'cal_joystick', None):
                    y = self.cal_joystick.get("left_y")
                    x = self.cal_joystick.get("left_x")
                    turn = self.cal_joystick.get("right_x")
                    rt = max(0.0, self.cal_joystick.get("rt"))
                    lb = bool(self.cal_joystick.get_button(4))
                else:
                    raw_y = -self.joystick.get_axis(1)
                    raw_x = self.joystick.get_axis(0)
                    num_axes = self.joystick.get_numaxes()
                    raw_turn = self.joystick.get_axis(2) if num_axes > 2 else 0.0
                    y = 0.0 if abs(raw_y) < 0.06 else raw_y
                    x = 0.0 if abs(raw_x) < 0.06 else raw_x
                    turn = 0.0 if abs(raw_turn) < 0.06 else raw_turn
                    rt = 0.0
                    lb = False

                # Чувствительность и турбо:
                # Базовый лимит: self.max_speed (дефолт 65%)
                # Зажатый RT: турбо до 100%
                # Зажатый LB: медленный режим 30%
                if lb:
                    speed = 0.30
                else:
                    speed = self.max_speed + (1.0 - self.max_speed) * rt

                if abs(y) > 0.01 or abs(x) > 0.01 or abs(turn) > 0.01:
                    # Меканум кинематика (FL=0, BL=1, FR=2, BR=3)
                    fl = y + x + turn
                    bl = y - x + turn
                    fr = y - x - turn
                    br = y + x - turn

                    max_mag = max(abs(fl), abs(bl), abs(fr), abs(br), 1.0)
                    fl = (fl / max_mag) * speed
                    bl = (bl / max_mag) * speed
                    fr = (fr / max_mag) * speed
                    br = (br / max_mag) * speed

                    self._set_targets(fl, bl, fr, br)
                elif not self.pressed_keys:
                    self._set_targets(0.0, 0.0, 0.0, 0.0)

                if hasattr(self, 'lbl_gp_axes'):
                    self.lbl_gp_axes.config(text=f"Стики: Y={y:.2f} | X(стрейф)={x:.2f} | Turn={turn:.2f} | Скорость={int(speed*100)}%")
            except Exception:
                pass

        # Обновление лейбла текущей мощности
        with self.cmd_lock:
            m0, m1, m2, m3 = self.m0_target, self.m1_target, self.m2_target, self.m3_target

        self.lbl_motor_out.config(
            text=f"FL(0): {m0*100:+.0f}% | BL(1): {m1*100:+.0f}% | FR(2): {m2*100:+.0f}% | BR(3): {m3*100:+.0f}%"
        )

        if self.running:
            self.root.after(30, self._game_loop)

    def _network_sender_loop(self):
        """Фоновый поток постоянной отправки скоростей 4 моторов на робота"""
        last_sent = None
        while self.running:
            with self.cmd_lock:
                m0 = self.m0_target
                m1 = self.m1_target
                m2 = self.m2_target
                m3 = self.m3_target

            cur = (round(m0, 2), round(m1, 2), round(m2, 2), round(m3, 2))
            if cur != last_sent or cur != (0.0, 0.0, 0.0, 0.0):
                cmd = f"DRIVE:{m0:.3f},{m1:.3f},{m2:.3f},{m3:.3f}"
                self._send_raw_command(cmd, timeout=0.5)
                last_sent = cur
            time.sleep(0.04)

    def _heartbeat_loop(self):
        """Фоновый пинг для контроля доступности робота"""
        consecutive_errors = 0
        while self.running:
            start = time.time()
            res = self._send_raw_command("HEARTBEAT", timeout=0.8)
            elapsed = (time.time() - start) * 1000.0

            if res == "OK":
                consecutive_errors = 0
                self.is_connected = True
                self.ping_ms = max(1, int(elapsed))
                self.root.after(0, self._update_status_ok)
            else:
                consecutive_errors += 1
                if consecutive_errors >= 2:
                    self.is_connected = False
                    self.ping_ms = 0
                    self.root.after(0, self._update_status_err)

            time.sleep(0.25)

    def _update_status_ok(self):
        self.lbl_status.config(
            text=f"● СВЯЗЬ АКТИВНА ({self.ping_ms} ms)",
            bg="#064e3b", fg="#10b981"
        )
        self.lbl_hint_status.config(
            text=f"✅ Соединение активно ({self.robot_ip}:{self.port})", fg="#10b981"
        )

    def _update_status_err(self):
        if self.last_error_type == "REFUSED":
            self.lbl_status.config(
                text="⚠️ ПОРТ ЗАКРЫТ",
                bg="#78350f", fg="#f59e0b"
            )
            self.lbl_hint_status.config(
                text=f"⚠️ Робот отвечает, но сервер chn.py не запущен! Нажмите '⚡ Запустить на роботе (SSH)'",
                fg="#f59e0b"
            )
        elif self.last_error_type == "TIMEOUT":
            self.lbl_status.config(
                text="○ НЕТ СВЯЗИ",
                bg="#450a0a", fg="#ef4444"
            )
            self.lbl_hint_status.config(
                text=f"❌ Таймаут {self.robot_ip}. Проверьте подключение к Wi-Fi робота.",
                fg="#ef4444"
            )
        else:
            self.lbl_status.config(
                text="○ НЕТ СВЯЗИ",
                bg="#450a0a", fg="#ef4444"
            )
            self.lbl_hint_status.config(
                text=f"❌ Нет связи с {self.robot_ip}:{self.port}",
                fg="#ef4444"
            )

    def _send_raw_command(self, cmd: str, timeout: float = 1.0) -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                s.connect((self.robot_ip, self.port))
                s.sendall(cmd.encode('utf-8'))
                res = s.recv(1024).decode('utf-8')
                self.last_error_type = "NONE"
                return res
        except ConnectionRefusedError:
            self.last_error_type = "REFUSED"
            return "ERR"
        except socket.timeout:
            self.last_error_type = "TIMEOUT"
            return "ERR"
        except OSError as e:
            code = getattr(e, 'winerror', None) or getattr(e, 'errno', None)
            if code in (10061, 111):
                self.last_error_type = "REFUSED"
            elif code in (10060, 110):
                self.last_error_type = "TIMEOUT"
            else:
                self.last_error_type = "OTHER"
            return "ERR"
        except Exception:
            self.last_error_type = "OTHER"
            return "ERR"

    def _send_opmode_run_mecanum(self):
        def _task():
            r1 = self._send_raw_command("INIT:teleop_mecanum.py", timeout=2.0)
            time.sleep(0.2)
            r2 = self._send_raw_command("START", timeout=2.0)
            print(f"[QuickDS] Запуск teleop_mecanum.py: {r1} -> {r2}")
        threading.Thread(target=_task, daemon=True).start()

    def _send_opmode_run_2m(self):
        def _task():
            r1 = self._send_raw_command("INIT:teleop_2m.py", timeout=2.0)
            time.sleep(0.2)
            r2 = self._send_raw_command("START", timeout=2.0)
            print(f"[QuickDS] Запуск teleop_2m.py: {r1} -> {r2}")
        threading.Thread(target=_task, daemon=True).start()

    def _send_opmode_stop(self):
        threading.Thread(target=self._send_raw_command, args=("STOP", 2.0), daemon=True).start()

    def close(self):
        self.running = False
        try:
            self.emergency_stop()
        except Exception:
            pass
        if self.local_server_proc and self.local_server_proc.poll() is None:
            try:
                self.local_server_proc.terminate()
            except Exception:
                pass
        self.root.destroy()


def main():
    root = tk.Tk()
    app = QuickDriverStation(root)
    root.protocol("WM_DELETE_WINDOW", app.close)
    root.mainloop()


if __name__ == "__main__":
    main()
