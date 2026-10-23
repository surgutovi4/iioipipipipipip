import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk, ImageDraw
import socket
import json
import os
import sys
import threading
import time
import subprocess

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False


CONF_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'network_conf.json')

def load_network_config():
    if not os.path.exists(CONF_FILE):
        return {"robot_ip": "192.168.4.1", "port": 65432}
    try:
        with open(CONF_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {"robot_ip": "192.168.4.1", "port": 65432}

def save_network_config(data):
    try:
        with open(CONF_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"[DS] Ошибка сохранения конфига: {e}")


def play_beep(freq=1000, duration=200):
    def _run():
        if HAS_WINSOUND:
            try:
                winsound.Beep(freq, duration)
            except Exception:
                pass
        else:
            print('\a', end='', flush=True)
    threading.Thread(target=_run, daemon=True).start()


class EternityDriverStation:
    def __init__(self, root):
        self.root = root
        self.root.title("Eternity Driver Station 2.0")

        self.is_fullscreen = True
        self.root.attributes('-fullscreen', True)
        self.root.configure(bg="#080c14")

        self.root.bind_all("<Escape>", lambda e: self.toggle_fullscreen())
        self.root.bind_all("<F11>", lambda e: self.toggle_fullscreen())

        self.conf = load_network_config()
        self.robot_ip = self.conf.get("robot_ip", "192.168.4.1")
        self.port = self.conf.get("port", 65432)

        self.colors = {
            "bg": "#080c14",
            "card": "#0f172a",
            "card_light": "#1e293b",
            "border": "#334155",
            "accent": "#0284c7",
            "accent_bright": "#00f0ff",
            "status_green": "#10b981",
            "status_green_bg": "#064e3b",
            "status_red": "#ef4444",
            "status_red_bg": "#7f1d1d",
            "status_yellow": "#f59e0b",
            "white": "#f8fafc",
            "gray": "#94a3b8",
            "dark_gray": "#475569"
        }

        self.phase = 0

        self.is_connected = False
        self.ping_ms = 0
        self.log_offset = 0
        self.autoscroll = True

        self.timer_running = False
        self.timer_seconds = 0

        self.setup_styles()
        self.setup_ui()

        self._running = True
        self.start_background_threads()

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("TCombobox",
                        fieldbackground=self.colors["card_light"],
                        background=self.colors["accent"],
                        foreground=self.colors["white"],
                        darkcolor=self.colors["border"],
                        lightcolor=self.colors["border"])

    def toggle_fullscreen(self):
        self.is_fullscreen = not self.is_fullscreen
        self.root.attributes('-fullscreen', self.is_fullscreen)
        if not self.is_fullscreen:
            self.root.geometry("1100x700")

    def send_command(self, command: str, timeout: float = 2.0) -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                s.connect((self.robot_ip, self.port))
                s.sendall(command.encode('utf-8'))
                res = s.recv(8192).decode('utf-8')
                return res
        except Exception:
            return "ERR_CONN"

    def start_background_threads(self):
        t_hb = threading.Thread(target=self._heartbeat_loop, daemon=True)
        t_hb.start()

        t_logs = threading.Thread(target=self._logs_loop, daemon=True)
        t_logs.start()

        t_stat = threading.Thread(target=self._status_monitor_loop, daemon=True)
        t_stat.start()

        self.root.after(600, self.refresh_program_list)

    def _heartbeat_loop(self):
        while self._running:
            start = time.time()
            res = self.send_command("HEARTBEAT", timeout=0.2)
            elapsed = (time.time() - start) * 1000.0

            if res == "OK":
                self.is_connected = True
                self.ping_ms = max(1, int(elapsed))
            else:
                self.is_connected = False
                self.ping_ms = 0

            self.root.after(0, self._update_connection_ui)
            time.sleep(0.08)

    def _logs_loop(self):
        while self._running:
            if self.is_connected and self.phase != 0:
                res = self.send_command(f"LOGS:{self.log_offset}", timeout=0.5)
                if res and res != "ERR_CONN" and "|" in res:
                    new_offset_str, chunk = res.split("|", 1)
                    if new_offset_str.isdigit():
                        self.log_offset = int(new_offset_str)
                    if chunk:
                        self.root.after(0, lambda c=chunk: self._append_log(c))
            time.sleep(0.2)

    def _status_monitor_loop(self):
        while self._running:
            if self.is_connected and self.phase == 2:
                res = self.send_command("STATUS", timeout=0.5)
                if res == "IDLE":
                    self.root.after(0, self._auto_transition_to_teleop)
            time.sleep(0.4)

    def _auto_transition_to_teleop(self):
        play_beep(1200, 400)
        teleop_file = self.teleop_dropdown.get()
        if teleop_file and teleop_file != "[Нет]":
            self._append_log(f"\n> 🏁 АВТОНОМ ЗАВЕРШЕН! Автоматическая подготовка TeleOp ({teleop_file})...\n")
            res = self.send_command(f"INIT:{teleop_file}")
            self._append_log(f"> Ответ робота: {res}\n")
            self.phase = 3
            self._update_button_visual("СТАРТ TELEOP", "▶", "#059669", 30)
            self._start_match_timer(120)
        else:
            self._append_log(f"\n> 🏁 АВТОНОМ ЗАВЕРШЕН!\n")
            self.phase = 0
            self._update_button_visual("ГОТОВ?", "⚙", "#2563eb", 35)

    def _update_connection_ui(self):
        if self.is_connected:
            self.conn_badge.config(
                text=f"● СВЯЗЬ АКТИВНА  |  {self.robot_ip}:{self.port}  |  {self.ping_ms} ms",
                fg=self.colors["status_green"],
                bg=self.colors["status_green_bg"]
            )
        else:
            self.conn_badge.config(
                text=f"○ НЕТ СВЯЗИ  |  {self.robot_ip}:{self.port}  |  Ожидание...",
                fg=self.colors["status_red"],
                bg=self.colors["status_red_bg"]
            )

    def _append_log(self, text):
        self.log_text.insert("end", text)
        if self.autoscroll:
            self.log_text.see("end")

    def _start_match_timer(self, seconds):
        self.timer_seconds = seconds
        self.timer_running = True
        self._update_timer_tick()

    def _update_timer_tick(self):
        if not self.timer_running:
            return
        mins = self.timer_seconds // 60
        secs = self.timer_seconds % 60
        self.timer_label.config(text=f"{mins:02d}:{secs:02d}")

        if self.timer_seconds == 30 and self.phase == 2:
            play_beep(800, 300)
        elif self.timer_seconds == 20 and self.phase == 4:
            play_beep(1500, 600)
            self._append_log("> 🔔 ВНИМАНИЕ: ЭНДШПИЛЬ (Осталось 20 секунд)!\n")

        if self.timer_seconds > 0:
            self.timer_seconds -= 1
            self.root.after(1000, self._update_timer_tick)
        else:
            self.timer_running = False
            play_beep(600, 800)
            self._append_log("> 🛑 ВРЕМЯ МАТЧА ИСТЕКЛО!\n")

    def refresh_program_list(self):
        res = self.send_command("GET_LIST", timeout=1.5)
        if res and res != "ERR_CONN" and not res.startswith("Error"):
            files = [f.strip() for f in res.split(",") if f.strip()]
            if files:
                auto_files = ["[Нет]"] + [f for f in files if "auto" in f.lower()]
                teleop_files = [f for f in files if "teleop" in f.lower()] or files

                self.auto_dropdown['values'] = auto_files if len(auto_files) > 1 else ["[Нет]"] + files
                self.teleop_dropdown['values'] = teleop_files

                if not self.auto_dropdown.get() or self.auto_dropdown.get() not in self.auto_dropdown['values']:
                    self.auto_dropdown.set("auto_example.py" if "auto_example.py" in files else "[Нет]")

                if not self.teleop_dropdown.get() or self.teleop_dropdown.get() not in self.teleop_dropdown['values']:
                    self.teleop_dropdown.set("teleop_v1.py" if "teleop_v1.py" in files else files[0])

            self._append_log(f"> Список программ обновлен с робота ({len(files)} шт.)\n")

    def create_smooth_circle(self, size, color):
        res = size * 4
        img = Image.new("RGBA", (res, res), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.ellipse([0, 0, res-1, res-1], fill=color)
        img = img.resize((size, size), Image.LANCZOS)
        return ImageTk.PhotoImage(img)

    def setup_ui(self):
        self.header = tk.Frame(self.root, bg=self.colors["bg"], height=52)
        self.header.pack(side="top", fill="x", padx=12, pady=(10, 6))

        self.conn_badge = tk.Label(
            self.header, text="○ НЕТ СВЯЗИ  |  Ожидание...",
            fg=self.colors["status_red"], bg=self.colors["status_red_bg"],
            font=("Segoe UI", 10, "bold"), padx=14, pady=6, relief="flat"
        )
        self.conn_badge.pack(side="left")

        self.timer_box = tk.Frame(self.header, bg=self.colors["card"], padx=15, pady=4)
        self.timer_box.pack(side="left", padx=15)
        tk.Label(self.timer_box, text="ТАЙМЕР:", fg=self.colors["gray"], bg=self.colors["card"],
                 font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 6))
        self.timer_label = tk.Label(self.timer_box, text="00:00", fg=self.colors["accent_bright"],
                                    bg=self.colors["card"], font=("Consolas", 14, "bold"))
        self.timer_label.pack(side="left")

        tk.Button(self.header, text="🗖 Экран", fg=self.colors["white"], bg=self.colors["card"],
                  activebackground=self.colors["accent"], font=("Segoe UI", 9), padx=8, pady=4,
                  command=self.toggle_fullscreen, relief="flat").pack(side="right", padx=3)

        tk.Button(self.header, text="🔄 Обновить", fg=self.colors["white"], bg=self.colors["card"],
                  activebackground=self.colors["accent"], font=("Segoe UI", 9), padx=8, pady=4,
                  command=self.refresh_program_list, relief="flat").pack(side="right", padx=3)

        tk.Button(self.header, text="⚙ Сеть (IP)", fg=self.colors["white"], bg=self.colors["card"],
                  activebackground=self.colors["accent"], font=("Segoe UI", 9), padx=10, pady=4,
                  command=self.open_network_settings, relief="flat").pack(side="right", padx=3)

        tk.Button(self.header, text="🎮 Bluetooth", fg=self.colors["accent_bright"], bg=self.colors["card"],
                  activebackground=self.colors["accent"], font=("Segoe UI", 9, "bold"), padx=12, pady=4,
                  command=self.open_bluetooth_manager, relief="flat").pack(side="right", padx=3)

        self.container = tk.Frame(self.root, bg=self.colors["bg"])
        self.container.pack(expand=True, fill="both", padx=12, pady=4)

        self.left_col = tk.Frame(self.container, bg=self.colors["bg"])
        self.left_col.place(relx=0, rely=0, relwidth=0.44, relheight=1)

        self.controllers_box = tk.Frame(self.left_col, bg=self.colors["card"], padx=10, pady=8, highlightbackground=self.colors["border"], highlightthickness=1)
        self.controllers_box.place(relx=0, rely=0, relwidth=0.98, relheight=0.11)

        self.js1_frame = tk.Frame(self.controllers_box, bg=self.colors["card"])
        self.js1_frame.pack(side="left", expand=True)
        tk.Label(self.js1_frame, text="🎮", fg=self.colors["status_green"], bg=self.colors["card"], font=("Arial", 18)).pack(side="left", padx=3)
        tk.Label(self.js1_frame, text="Driver 1: Start+A", fg=self.colors["status_green"], bg=self.colors["card"], font=("Segoe UI", 10, "bold")).pack(side="left")

        self.js2_frame = tk.Frame(self.controllers_box, bg=self.colors["card"])
        self.js2_frame.pack(side="left", expand=True)
        tk.Label(self.js2_frame, text="🎮", fg=self.colors["status_yellow"], bg=self.colors["card"], font=("Arial", 18)).pack(side="left", padx=3)
        tk.Label(self.js2_frame, text="Driver 2: Start+B", fg=self.colors["status_yellow"], bg=self.colors["card"], font=("Segoe UI", 10, "bold")).pack(side="left")

        self.prog_box = tk.Frame(self.left_col, bg=self.colors["card"], padx=14, pady=10, highlightbackground=self.colors["border"], highlightthickness=1)
        self.prog_box.place(relx=0, rely=0.13, relwidth=0.98, relheight=0.25)

        tk.Label(self.prog_box, text="1. АВТОНОМНЫЙ ПЕРИОД:", fg=self.colors["gray"],
                 bg=self.colors["card"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.auto_dropdown = ttk.Combobox(self.prog_box, values=["auto_example.py", "[Нет]"], state="readonly", font=("Segoe UI", 10))
        self.auto_dropdown.set("auto_example.py")
        self.auto_dropdown.pack(fill="x", pady=(2, 8))

        tk.Label(self.prog_box, text="2. УПРАВЛЯЕМЫЙ ПЕРИОД (TELEOP):", fg=self.colors["gray"],
                 bg=self.colors["card"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.teleop_dropdown = ttk.Combobox(self.prog_box, values=["teleop_mecanum.py", "teleop_v1.py", "teleop_2m.py"], state="readonly", font=("Segoe UI", 10))
        self.teleop_dropdown.set("teleop_mecanum.py")
        self.teleop_dropdown.pack(fill="x", pady=2)

        self.btn_zone = tk.Frame(self.left_col, bg=self.colors["card"], highlightbackground=self.colors["border"], highlightthickness=1)
        self.btn_zone.place(relx=0, rely=0.40, relwidth=0.98, relheight=0.58)

        self.canvas = tk.Canvas(self.btn_zone, width=190, height=190, bg=self.colors["card"], highlightthickness=0)
        self.canvas.place(relx=0.5, rely=0.42, anchor="center")

        center_x = 95
        center_y = 95

        self.current_circle_img = self.create_smooth_circle(170, "#2563eb")
        self.circle = self.canvas.create_image(center_x, center_y, image=self.current_circle_img)

        self.icon_id = self.canvas.create_text(center_x, center_y - 12, text="⚙", fill="white",
                                               font=("Segoe UI", 32), anchor="center")
        self.label_id = self.canvas.create_text(center_x, center_y + 30, text="ГОТОВ?", fill="white",
                                                font=("Segoe UI", 13, "bold"), anchor="center")

        for item in (self.circle, self.icon_id, self.label_id):
            self.canvas.tag_bind(item, "<Button-1>", self.on_main_button_click)

        self.btn_estop = tk.Button(
            self.btn_zone, text="🛑 АВАРИЙНЫЙ СТОП (E-STOP)",
            fg="white", bg="#991b1b", activebackground="#dc2626",
            font=("Segoe UI", 10, "bold"), relief="flat", pady=6,
            command=self.emergency_stop
        )
        self.btn_estop.place(relx=0.5, rely=0.88, anchor="center", relwidth=0.85)

        self.right_col = tk.Frame(self.container, bg=self.colors["card"], highlightbackground=self.colors["border"], highlightthickness=1)
        self.right_col.place(relx=0.45, rely=0, relwidth=0.55, relheight=0.98)

        log_header = tk.Frame(self.right_col, bg=self.colors["card_light"], height=36)
        log_header.pack(fill="x")

        tk.Label(log_header, text="💻 ЖУРНАЛ МАТЧА / ТЕЛЕМЕТРИЯ", fg="white", bg=self.colors["card_light"],
                 font=("Segoe UI", 10, "bold"), padx=12, pady=6).pack(side="left")

        tk.Button(log_header, text="Очистить", fg=self.colors["gray"], bg=self.colors["card"],
                  font=("Segoe UI", 8), padx=8, pady=2, command=self.clear_logs, relief="flat").pack(side="right", padx=6)

        self.log_text = tk.Text(self.right_col, bg="#050811", fg=self.colors["white"],
                                font=("Consolas", 10), borderwidth=0, padx=12, pady=10)
        self.log_text.pack(expand=True, fill="both")
        self.log_text.insert("end", "> Eternity Driver Station 2.0 запущена.\n> Подключите геймпады и нажмите 'ГОТОВ'.\n")

    def _update_button_visual(self, text, icon, color, size):
        self.canvas.itemconfig(self.icon_id, text=icon, font=("Segoe UI", size))
        self.canvas.itemconfig(self.label_id, text=text)
        new_img = self.create_smooth_circle(170, color)
        self.current_circle_img = new_img
        self.canvas.itemconfig(self.circle, image=new_img)

    def on_main_button_click(self, event=None):
        auto_file = self.auto_dropdown.get()
        teleop_file = self.teleop_dropdown.get()
        has_auto = auto_file and auto_file != "[Нет]"

        if self.phase == 0:
            target_file = auto_file if has_auto else teleop_file
            if not target_file or target_file == "[Нет]":
                messagebox.showwarning("Ошибка", "Выберите программу!")
                return

            self.clear_logs()
            self._append_log(f"> [INIT] Инициализация программы: {target_file}...\n")
            play_beep(900, 150)
            self.log_offset = 0

            res = self.send_command(f"INIT:{target_file}")
            self._append_log(f"> Ответ робота: {res}\n")

            if "Error" not in res and res != "ERR_CONN":
                if has_auto:
                    self.phase = 1
                    self._update_button_visual("СТАРТ АВТОНОМ", "▶", "#059669", 32)
                else:
                    self.phase = 3
                    self._update_button_visual("СТАРТ TELEOP", "▶", "#059669", 30)

        elif self.phase == 1:
            self._append_log(f"> [START] СТАРТ АВТОНОМНОГО ПЕРИОДА (30 сек)!\n")
            play_beep(1400, 300)
            res = self.send_command("START")
            self._append_log(f"> Ответ робота: {res}\n")
            if res == "Started":
                self.phase = 2
                self._update_button_visual("СТОП АВТОНОМ", "■", "#dc2626", 45)
                self._start_match_timer(30)

        elif self.phase == 2:
            self._append_log(f"> [STOP] АВТОНОМ ОСТАНОВЛЕН ВРУЧНУЮ.\n")
            self.send_command("STOP")
            self._auto_transition_to_teleop()

        elif self.phase == 3:
            self._append_log(f"> [START] СТАРТ TELEOP ПЕРИОДА (120 сек)!\n")
            play_beep(1400, 300)
            res = self.send_command("START")
            self._append_log(f"> Ответ робота: {res}\n")
            if res == "Started":
                self.phase = 4
                self._update_button_visual("СТОП МАТЧ", "■", "#dc2626", 45)
                self._start_match_timer(120)

        elif self.phase == 4:
            self.emergency_stop()

    def emergency_stop(self):
        play_beep(500, 500)
        self.timer_running = False
        self._append_log(f"> 🛑 [STOP] ПОЛНАЯ ОСТАНОВКА РОБОТА.\n")
        res = self.send_command("STOP")
        self._append_log(f"> Ответ робота: {res}\n")
        self.phase = 0
        self._update_button_visual("ГОТОВ?", "⚙", "#2563eb", 35)

    def clear_logs(self):
        self.log_text.delete("1.0", "end")

    def open_network_settings(self):
        win = tk.Toplevel(self.root)
        win.title("Настройки сети робота")
        win.geometry("400x260")
        win.configure(bg=self.colors["card"])
        win.transient(self.root)
        win.grab_set()

        tk.Label(win, text="Параметры подключения к роботу", fg="white", bg=self.colors["card"],
                 font=("Segoe UI", 12, "bold")).pack(pady=(15, 10))

        frame = tk.Frame(win, bg=self.colors["card"], padx=20)
        frame.pack(fill="x")

        tk.Label(frame, text="IP-адрес робота (Raspberry Pi):", fg=self.colors["gray"], bg=self.colors["card"]).pack(anchor="w")
        ip_entry = tk.Entry(frame, font=("Segoe UI", 11), bg=self.colors["card_light"], fg="white", insertbackground="white")
        ip_entry.insert(0, self.robot_ip)
        ip_entry.pack(fill="x", pady=(2, 10))

        tk.Label(frame, text="TCP-порт Control Hub:", fg=self.colors["gray"], bg=self.colors["card"]).pack(anchor="w")
        port_entry = tk.Entry(frame, font=("Segoe UI", 11), bg=self.colors["card_light"], fg="white", insertbackground="white")
        port_entry.insert(0, str(self.port))
        port_entry.pack(fill="x", pady=(2, 15))

        def save_and_apply():
            new_ip = ip_entry.get().strip()
            new_port_str = port_entry.get().strip()
            if not new_ip or not new_port_str.isdigit():
                messagebox.showerror("Ошибка", "Введите корректный IP и числовой порт!")
                return

            self.robot_ip = new_ip
            self.port = int(new_port_str)
            save_network_config({"robot_ip": self.robot_ip, "port": self.port})
            self._append_log(f"> Сетевой адрес изменен на {self.robot_ip}:{self.port}\n")
            win.destroy()

        tk.Button(win, text="Сохранить и подключиться", bg=self.colors["accent"], fg="white",
                  font=("Segoe UI", 10, "bold"), pady=6, command=save_and_apply, relief="flat").pack(fill="x", padx=20)

    def open_bluetooth_manager(self):
        win = tk.Toplevel(self.root)
        win.title("Bluetooth Менеджер геймпадов")
        win.geometry("600x500")
        win.configure(bg=self.colors["card"])
        win.transient(self.root)
        win.grab_set()

        tk.Label(win, text="Bluetooth подключение геймпадов на роботе", fg="white", bg=self.colors["card"],
                 font=("Segoe UI", 13, "bold")).pack(pady=(12, 6))

        manual_box = tk.Frame(win, bg=self.colors["card_light"], padx=10, pady=8, highlightbackground=self.colors["border"], highlightthickness=1)
        manual_box.pack(fill="x", padx=15, pady=6)

        tk.Label(manual_box, text="Быстрое сопряжение по MAC-адресу:", fg=self.colors["white"], bg=self.colors["card_light"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")

        m_row = tk.Frame(manual_box, bg=self.colors["card_light"])
        m_row.pack(fill="x", pady=4)

        mac_entry = tk.Entry(m_row, font=("Consolas", 11), bg="#050811", fg=self.colors["accent_bright"], insertbackground="white")
        mac_entry.insert(0, "AA:BB:CC:DD:EE:FF")
        mac_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))

        def do_pair_manual():
            mac = mac_entry.get().strip()
            if not mac or mac == "AA:BB:CC:DD:EE:FF":
                messagebox.showwarning("Внимание", "Укажите реальный MAC-адрес геймпада!")
                return
            status_lbl.config(text=f"Сопряжение с {mac} (переведите джойстик в режим Pairing)...", fg=self.colors["status_yellow"])
            win.update()
            res = self.send_command(f"BT_PAIR:{mac}", timeout=30.0)
            if "OK" in res:
                messagebox.showinfo("Успех", f"Геймпад {mac} успешно сопряжен и подключен!")
                status_lbl.config(text=f"Подключен: {mac}", fg=self.colors["status_green"])
            else:
                messagebox.showerror("Ошибка", f"Не удалось подключить: {res}")
                status_lbl.config(text="Ошибка подключения", fg=self.colors["status_red"])

        tk.Button(m_row, text="Подключить", bg=self.colors["accent"], fg="white",
                  font=("Segoe UI", 9, "bold"), padx=10, command=do_pair_manual, relief="flat").pack(side="right")

        list_frame = tk.Frame(win, bg=self.colors["card"])
        list_frame.pack(fill="both", expand=True, padx=15, pady=6)

        tree = ttk.Treeview(list_frame, columns=("MAC", "Name"), show="headings", height=8)
        tree.heading("MAC", text="MAC-адрес")
        tree.heading("Name", text="Имя устройства")
        tree.column("MAC", width=180)
        tree.column("Name", width=340)
        tree.pack(fill="both", expand=True)

        status_lbl = tk.Label(win, text="Готов к работе.", fg=self.colors["gray"], bg=self.colors["card"], font=("Segoe UI", 9))
        status_lbl.pack(pady=4)

        btn_row = tk.Frame(win, bg=self.colors["card"])
        btn_row.pack(fill="x", padx=15, pady=10)

        def do_scan():
            status_lbl.config(text="Сканирование Bluetooth эфира на роботе (4 сек)...", fg=self.colors["status_yellow"])
            win.update()
            tree.delete(*tree.get_children())
            res = self.send_command("BT_SCAN", timeout=8.0)
            if res and res != "ERR_CONN" and res != "EMPTY":
                for line in res.strip().splitlines():
                    if "|" in line:
                        mac, name = line.split("|", 1)
                        tree.insert("", "end", values=(mac, name))
                status_lbl.config(text="Сканирование завершено.", fg=self.colors["status_green"])
            else:
                status_lbl.config(text="Устройства не обнаружены.", fg=self.colors["status_red"])

        def do_pair_selected():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Внимание", "Выберите устройство из таблицы!")
                return
            item = tree.item(sel[0])
            mac = item['values'][0]
            mac_entry.delete(0, "end")
            mac_entry.insert(0, mac)
            do_pair_manual()

        def do_calibrate_local():
            cal_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib', 'calibrate.py')
            subprocess.Popen([sys.executable, cal_script], creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform.startswith('win') else 0)

        tk.Button(btn_row, text="🔍 Сканировать", bg=self.colors["card_light"], fg=self.colors["white"],
                  font=("Segoe UI", 9, "bold"), padx=10, pady=5, command=do_scan, relief="flat").pack(side="left", padx=4)

        tk.Button(btn_row, text="🔗 Подключить из списка", bg=self.colors["status_green_bg"], fg=self.colors["status_green"],
                  font=("Segoe UI", 9, "bold"), padx=10, pady=5, command=do_pair_selected, relief="flat").pack(side="left", padx=4)

        tk.Button(btn_row, text="🎯 Калибровка", bg=self.colors["card_light"], fg=self.colors["status_yellow"],
                  font=("Segoe UI", 9, "bold"), padx=10, pady=5, command=do_calibrate_local, relief="flat").pack(side="left", padx=4)

        tk.Button(btn_row, text="Закрыть", bg=self.colors["card_light"], fg="white",
                  font=("Segoe UI", 9), padx=12, pady=5, command=win.destroy, relief="flat").pack(side="right", padx=4)


if __name__ == "__main__":
    root = tk.Tk()
    app = EternityDriverStation(root)
    root.mainloop()