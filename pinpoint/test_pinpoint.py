"""
Eternity Control Hub 2.0 — Утилита тестирования одометрии Pinpoint (ESP32) на ПК
==============================================================================

Данная микро-программа позволяет протестировать и откалибровать датчик Pinpoint (ESP32-S3)
напрямую через USB-порт компьютера под Windows/Linux/macOS без использования
Raspberry Pi и контроллера робота.

Запуск GUI:
    py pinpoint/test_pinpoint.py

Запуск консольной версии (CLI):
    py pinpoint/test_pinpoint.py --cli
"""

import sys
import os
import time
import re
import glob
import math
import threading
import argparse

try:
    import serial
    import serial.tools.list_ports
    HAS_SERIAL = True
except ImportError:
    HAS_SERIAL = False

try:
    import tkinter as tk
    from tkinter import ttk, messagebox
    HAS_TKINTER = True
except ImportError:
    HAS_TKINTER = False


def list_available_ports():
    """Возвращает список доступных последовательных портов."""
    if not HAS_SERIAL:
        return []
    ports = []
    try:
        for p in serial.tools.list_ports.comports():
            ports.append(p.device)
    except Exception:
        pass

    if not ports:
        if sys.platform.startswith('win'):
            ports = [f"COM{i}" for i in range(1, 25)]
        elif sys.platform.startswith('linux'):
            ports = sorted(glob.glob('/dev/ttyACM*') + glob.glob('/dev/ttyUSB*'))
        elif sys.platform.startswith('darwin'):
            ports = sorted(glob.glob('/dev/tty.usbmodem*') + glob.glob('/dev/tty.usbserial*'))

    return ports


class PinpointReader:
    """Класс для чтения и декодирования пакетов от ESP32 Pinpoint."""

    def __init__(self, port: str, baudrate: int = 115200, on_data=None, on_raw=None):
        self.port = port
        self.baudrate = baudrate
        self.on_data = on_data
        self.on_raw = on_raw

        self.ser = None
        self.is_running = False
        self.thread = None

        self.x = 0.0
        self.y = 0.0
        self.heading = 0.0
        self.packet_count = 0
        self.last_packet_time = 0.0
        self.freq_hz = 0.0

        self._calc_freq_counter = 0
        self._calc_freq_start = time.time()

    def connect(self) -> bool:
        if not HAS_SERIAL:
            raise RuntimeError("Библиотека 'pyserial' не установлена! Выполните: py -m pip install pyserial")

        try:
            self.ser = serial.Serial(self.port, self.baudrate, timeout=0.5)
            self.is_running = True
            self.thread = threading.Thread(target=self._read_loop, daemon=True)
            self.thread.start()
            return True
        except Exception as e:
            self.is_running = False
            raise e

    def disconnect(self):
        self.is_running = False
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None

    def send_command(self, cmd: str):
        if self.ser and self.ser.is_open:
            if not cmd.endswith('\n'):
                cmd += '\n'
            self.ser.write(cmd.encode('utf-8'))
            self.ser.flush()

    def reset_pose(self, x: float = 0.0, y: float = 0.0, heading: float = 0.0):
        cmd = f"RESET:{x:.2f},{y:.2f},{heading:.2f}\n"
        self.send_command(cmd)

    def _read_loop(self):
        while self.is_running and self.ser and self.ser.is_open:
            try:
                raw_line = self.ser.readline().decode('utf-8', errors='ignore').strip()
                if not raw_line:
                    continue

                if self.on_raw:
                    self.on_raw(raw_line)

                parsed = self._parse_line(raw_line)
                if parsed is not None:
                    x, y, h = parsed
                    self.x = x
                    self.y = y
                    self.heading = h
                    self.packet_count += 1
                    self.last_packet_time = time.time()

                    # Подсчет частоты пакетов
                    self._calc_freq_counter += 1
                    now = time.time()
                    elapsed = now - self._calc_freq_start
                    if elapsed >= 0.5:
                        self.freq_hz = self._calc_freq_counter / elapsed
                        self._calc_freq_counter = 0
                        self._calc_freq_start = now

                    if self.on_data:
                        self.on_data(self.x, self.y, self.heading, self.freq_hz, self.packet_count)

            except Exception:
                time.sleep(0.01)

    def _parse_line(self, line: str):
        # 1. Поиск по формату "X: 123.45 Y: 56.78 H: 0.00"
        match_x = re.search(r'[Xx]:\s*([-\d.]+)', line)
        match_y = re.search(r'[Yy]:\s*([-\d.]+)', line)
        match_h = re.search(r'[Hh(Heading)(deg)]:\s*([-\d.]+)', line)

        if match_x and match_y:
            try:
                x = float(match_x.group(1))
                y = float(match_y.group(1))
                h = float(match_h.group(1)) if match_h else 0.0
                return x, y, h
            except ValueError:
                pass

        # 2. Поиск CSV: "123.45, 56.78, 0.00"
        parts = [p.strip() for p in line.replace(';', ',').split(',') if p.strip()]
        if len(parts) >= 3:
            try:
                x = float(parts[0])
                y = float(parts[1])
                h = float(parts[2])
                return x, y, h
            except ValueError:
                pass

        return None


# ==============================================================================
# GUI РЕЖИМ (TKINTER)
# ==============================================================================

class PinpointTestApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Eternity Pinpoint Test — ESP32-S3 Odometry Monitor")
        self.root.geometry("900x680")
        self.root.minsize(800, 600)

        self.reader = None
        self.trail = []
        self.max_trail = 500
        self.canvas_scale = 0.5  # пикселей на мм (1 мм = 0.5 px)

        self._build_ui()
        self._refresh_ports()

    def _build_ui(self):
        # Стиль
        style = ttk.Style()
        style.theme_use('clam')

        # 1. Верхняя панель подключения
        top_frame = ttk.LabelFrame(self.root, text=" 🔌 Подключение к ESP32 Pinpoint ", padding=10)
        top_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(top_frame, text="COM Порт:").pack(side=tk.LEFT, padx=5)
        self.port_combo = ttk.Combobox(top_frame, width=15, state="readonly")
        self.port_combo.pack(side=tk.LEFT, padx=5)

        btn_refresh = ttk.Button(top_frame, text="🔄 Обновить", command=self._refresh_ports)
        btn_refresh.pack(side=tk.LEFT, padx=5)

        ttk.Label(top_frame, text="Бод:").pack(side=tk.LEFT, padx=(15, 5))
        self.baud_combo = ttk.Combobox(top_frame, width=8, values=["115200", "921600", "57600"], state="readonly")
        self.baud_combo.set("115200")
        self.baud_combo.pack(side=tk.LEFT, padx=5)

        self.btn_connect = ttk.Button(top_frame, text="⚡ Подключиться", command=self._toggle_connect)
        self.btn_connect.pack(side=tk.LEFT, padx=15)

        self.lbl_status = ttk.Label(top_frame, text="⚪ Не подключено", font=("Segoe UI", 9, "bold"), foreground="gray")
        self.lbl_status.pack(side=tk.LEFT, padx=10)

        # 2. Главная область: Слева значения и поле, справа консоль
        main_paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_paned.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Левая колонка
        left_frame = ttk.Frame(main_paned)
        main_paned.add(left_frame, weight=3)

        # Блок цифровых индикаторов (Большие цифры)
        telemetry_frame = ttk.LabelFrame(left_frame, text=" 📍 Текущие показания одометрии ", padding=10)
        telemetry_frame.pack(fill=tk.X, pady=5)

        grid_frame = ttk.Frame(telemetry_frame)
        grid_frame.pack(fill=tk.X)

        # X
        ttk.Label(grid_frame, text="X (мм):", font=("Segoe UI", 11)).grid(row=0, column=0, sticky="w", padx=5, pady=2)
        self.lbl_val_x = ttk.Label(grid_frame, text="0.00", font=("Segoe UI", 16, "bold"), foreground="#007acc")
        self.lbl_val_x.grid(row=0, column=1, sticky="w", padx=5, pady=2)

        # Y
        ttk.Label(grid_frame, text="Y (мм):", font=("Segoe UI", 11)).grid(row=0, column=2, sticky="w", padx=(20, 5), pady=2)
        self.lbl_val_y = ttk.Label(grid_frame, text="0.00", font=("Segoe UI", 16, "bold"), foreground="#28a745")
        self.lbl_val_y.grid(row=0, column=3, sticky="w", padx=5, pady=2)

        # Heading
        ttk.Label(grid_frame, text="Угол (°):", font=("Segoe UI", 11)).grid(row=0, column=4, sticky="w", padx=(20, 5), pady=2)
        self.lbl_val_h = ttk.Label(grid_frame, text="0.00°", font=("Segoe UI", 16, "bold"), foreground="#d9534f")
        self.lbl_val_h.grid(row=0, column=5, sticky="w", padx=5, pady=2)

        # Частота и пакеты
        self.lbl_freq = ttk.Label(telemetry_frame, text="Частота: 0.0 Гц | Пакетов: 0", font=("Segoe UI", 9), foreground="gray")
        self.lbl_freq.pack(anchor="w", pady=(5, 0))

        # Холст визуализации движения (2D Field)
        canvas_frame = ttk.LabelFrame(left_frame, text=" 🗺️ 2D Координатная плоскость (Поле) ", padding=5)
        canvas_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.canvas = tk.Canvas(canvas_frame, bg="#1e1e1e", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # Кнопки под холстом
        cv_ctrl_frame = ttk.Frame(canvas_frame)
        cv_ctrl_frame.pack(fill=tk.X, pady=(5, 0))

        btn_clear = ttk.Button(cv_ctrl_frame, text="🧹 Очистить трек", command=self._clear_trail)
        btn_clear.pack(side=tk.LEFT, padx=5)

        ttk.Label(cv_ctrl_frame, text="Масштаб:").pack(side=tk.LEFT, padx=(15, 5))
        btn_zoom_in = ttk.Button(cv_ctrl_frame, text="➕", width=3, command=lambda: self._zoom(1.25))
        btn_zoom_in.pack(side=tk.LEFT, padx=2)
        btn_zoom_out = ttk.Button(cv_ctrl_frame, text="➖", width=3, command=lambda: self._zoom(0.8))
        btn_zoom_out.pack(side=tk.LEFT, padx=2)
        self.lbl_zoom = ttk.Label(cv_ctrl_frame, text=f"1 мм = {self.canvas_scale:.2f} px")
        self.lbl_zoom.pack(side=tk.LEFT, padx=5)

        # Правая колонка: Управление и Логи
        right_frame = ttk.Frame(main_paned)
        main_paned.add(right_frame, weight=2)

        # Блок команд
        cmd_frame = ttk.LabelFrame(right_frame, text=" 🕹️ Управление и калибровка ", padding=10)
        cmd_frame.pack(fill=tk.X, pady=5)

        btn_reset_zero = ttk.Button(cmd_frame, text="🎯 Сбросить в (0, 0, 0°)", command=self._cmd_reset_zero)
        btn_reset_zero.pack(fill=tk.X, pady=3)

        # Диаметр колеса
        diam_box = ttk.Frame(cmd_frame)
        diam_box.pack(fill=tk.X, pady=5)
        ttk.Label(diam_box, text="Диаметр (мм):").pack(side=tk.LEFT)
        self.entry_diameter = ttk.Entry(diam_box, width=8)
        self.entry_diameter.insert(0, "50.0")
        self.entry_diameter.pack(side=tk.LEFT, padx=5)
        btn_send_diam = ttk.Button(diam_box, text="Задать колесо", command=self._cmd_send_diameter)
        btn_send_diam.pack(side=tk.LEFT)

        # Задать точную позу
        custom_box = ttk.Frame(cmd_frame)
        custom_box.pack(fill=tk.X, pady=5)
        ttk.Label(custom_box, text="X:").pack(side=tk.LEFT)
        self.entry_x = ttk.Entry(custom_box, width=5)
        self.entry_x.insert(0, "0")
        self.entry_x.pack(side=tk.LEFT, padx=2)
        ttk.Label(custom_box, text="Y:").pack(side=tk.LEFT)
        self.entry_y = ttk.Entry(custom_box, width=5)
        self.entry_y.insert(0, "0")
        self.entry_y.pack(side=tk.LEFT, padx=2)
        ttk.Label(custom_box, text="H:").pack(side=tk.LEFT)
        self.entry_h = ttk.Entry(custom_box, width=5)
        self.entry_h.insert(0, "0")
        self.entry_h.pack(side=tk.LEFT, padx=2)
        btn_set_custom = ttk.Button(custom_box, text="Установить", command=self._cmd_set_custom)
        btn_set_custom.pack(side=tk.LEFT, padx=5)

        # Блок терминала / логов
        log_frame = ttk.LabelFrame(right_frame, text=" 📜 Необработанный поток данных (Serial) ", padding=5)
        log_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.txt_log = tk.Text(log_frame, bg="#181818", fg="#dcdcdc", font=("Consolas", 9), height=15)
        self.txt_log.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        scroll = ttk.Scrollbar(log_frame, command=self.txt_log.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.txt_log.config(yscrollcommand=scroll.set)

        self.canvas.bind("<Configure>", lambda e: self._draw_field())

    def _refresh_ports(self):
        ports = list_available_ports()
        self.port_combo['values'] = ports
        if ports:
            self.port_combo.current(0)
        else:
            self.port_combo.set("Нет портов")

    def _toggle_connect(self):
        if self.reader and self.reader.is_running:
            self.reader.disconnect()
            self.reader = None
            self.btn_connect.config(text="⚡ Подключиться")
            self.lbl_status.config(text="⚪ Отключено", foreground="gray")
            return

        port = self.port_combo.get()
        if not port or port == "Нет портов":
            messagebox.showwarning("Внимание", "Выберите последовательный порт!")
            return

        baud = int(self.baud_combo.get())

        try:
            self.reader = PinpointReader(
                port=port,
                baudrate=baud,
                on_data=self._on_telemetry_data,
                on_raw=self._on_raw_line
            )
            self.reader.connect()
            self.btn_connect.config(text="❌ Отключиться")
            self.lbl_status.config(text=f"🟢 Подключено ({port})", foreground="#28a745")
        except Exception as e:
            messagebox.showerror("Ошибка подключения", f"Не удалось открыть порт {port}:\n{e}")

    def _on_telemetry_data(self, x, y, h, freq, count):
        self.root.after(0, self._update_ui_telemetry, x, y, h, freq, count)

    def _update_ui_telemetry(self, x, y, h, freq, count):
        self.lbl_val_x.config(text=f"{x:.2f}")
        self.lbl_val_y.config(text=f"{y:.2f}")
        self.lbl_val_h.config(text=f"{h:.2f}°")
        self.lbl_freq.config(text=f"Частота: {freq:.1f} Гц | Пакетов: {count}")

        # Добавляем точку в трек
        self.trail.append((x, y))
        if len(self.trail) > self.max_trail:
            self.trail.pop(0)

        self._draw_field()

    def _on_raw_line(self, line):
        self.root.after(0, self._append_log, line)

    def _append_log(self, line):
        self.txt_log.insert(tk.END, line + "\n")
        self.txt_log.see(tk.END)
        # Ограничение размера лога
        lines = int(self.txt_log.index('end-1c').split('.')[0])
        if lines > 200:
            self.txt_log.delete("1.0", "50.0")

    def _cmd_reset_zero(self):
        if self.reader:
            self.reader.reset_pose(0.0, 0.0, 0.0)
            self.trail.clear()
            self._draw_field()

    def _cmd_send_diameter(self):
        if self.reader:
            try:
                d = float(self.entry_diameter.get())
                self.reader.send_command(f"DIAMETER:{d:.2f}")
            except ValueError:
                messagebox.showerror("Ошибка", "Некорректное значение диаметра!")

    def _cmd_set_custom(self):
        if self.reader:
            try:
                x = float(self.entry_x.get())
                y = float(self.entry_y.get())
                h = float(self.entry_h.get())
                self.reader.reset_pose(x, y, h)
            except ValueError:
                messagebox.showerror("Ошибка", "Введите числа для X, Y, H!")

    def _clear_trail(self):
        self.trail.clear()
        self._draw_field()

    def _zoom(self, factor):
        self.canvas_scale *= factor
        self.canvas_scale = max(0.05, min(5.0, self.canvas_scale))
        self.lbl_zoom.config(text=f"1 мм = {self.canvas_scale:.2f} px")
        self._draw_field()

    def _draw_field(self):
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w < 10 or h < 10:
            return

        self.canvas.delete("all")

        # Центр поля
        cx = w / 2
        cy = h / 2

        # Сетка (каждые 100 мм и 500 мм)
        step_mm = 100.0
        grid_px = step_mm * self.canvas_scale

        if grid_px > 10:
            # Вертикальные линии
            x = cx % grid_px
            while x < w:
                color = "#333333" if abs(x - cx) > 1 else "#555555"
                self.canvas.create_line(x, 0, x, h, fill=color)
                x += grid_px

            # Горизонтальные линии
            y = cy % grid_px
            while y < h:
                color = "#333333" if abs(y - cy) > 1 else "#555555"
                self.canvas.create_line(0, y, w, y, fill=color)
                y += grid_px

        # Оси координат
        self.canvas.create_line(0, cy, w, cy, fill="#555555", width=2)
        self.canvas.create_line(cx, 0, cx, h, fill="#555555", width=2)

        # Отрисовка траектории (следа)
        if len(self.trail) > 1:
            pts = []
            for tx, ty in self.trail:
                # Математический Y направлен вверх, на экране вниз (-ty)
                px = cx + tx * self.canvas_scale
                py = cy - ty * self.canvas_scale
                pts.extend([px, py])
            self.canvas.create_line(*pts, fill="#00ffff", width=2, smooth=True)

        # Текущая позиция робота / одометрии
        cur_x = self.reader.x if self.reader else 0.0
        cur_y = self.reader.y if self.reader else 0.0
        cur_h = self.reader.heading if self.reader else 0.0

        rob_px = cx + cur_x * self.canvas_scale
        rob_py = cy - cur_y * self.canvas_scale

        # Маркер точки (робот)
        r = 8
        self.canvas.create_oval(rob_px - r, rob_py - r, rob_px + r, rob_py + r, fill="#ffcc00", outline="#ffffff", width=2)

        # Стрелка направления (Heading)
        rad = math.radians(cur_h)
        arrow_len = 25
        # В робототехнике 0° = вперед (ось Y) или вправо (ось X)
        ax = rob_px + arrow_len * math.sin(rad)
        ay = rob_py - arrow_len * math.cos(rad)
        self.canvas.create_line(rob_px, rob_py, ax, ay, fill="#ff3333", width=3, arrow=tk.LAST)


# ==============================================================================
# КОНСОЛЬНЫЙ РЕЖИМ (CLI)
# ==============================================================================

def run_cli(port=None, baudrate=115200):
    print("=" * 65)
    print(" ⚡ Eternity Pinpoint CLI Monitor (ESP32-S3)")
    print("=" * 65)

    if not port:
        ports = list_available_ports()
        if not ports:
            print("[!] Доступных COM портов не обнаружено!")
            return
        print("Доступные порты:", ", ".join(ports))
        port = ports[0]

    print(f"[*] Подключение к порту {port} ({baudrate} бод)...")

    def on_data(x, y, h, freq, count):
        print(f"\r[Pinpoint] X: {x:8.2f} mm | Y: {y:8.2f} mm | Heading: {h:6.2f}° | Freq: {freq:4.1f} Hz | Pkts: {count}", end="", flush=True)

    reader = PinpointReader(port=port, baudrate=baudrate, on_data=on_data)
    try:
        reader.connect()
        print("[OK] Подключено! Вращайте энкодер. Нажмите Ctrl+C для выхода.")
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[*] Завершение работы...")
    finally:
        reader.disconnect()


# ==============================================================================
# ТОЧКА ВХОДА
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(description="Pinpoint ESP32 Odometry Test Tool")
    parser.add_argument("--cli", action="store_true", help="Запустить в консольном режиме")
    parser.add_argument("--port", type=str, default=None, help="COM порт (например COM3 или /dev/ttyACM0)")
    parser.add_argument("--baud", type=int, default=115200, help="Скорость бод (по умолчанию 115200)")

    args = parser.parse_args()

    if args.cli or not HAS_TKINTER:
        run_cli(port=args.port, baudrate=args.baud)
    else:
        root = tk.Tk()
        app = PinpointTestApp(root)
        root.mainloop()


if __name__ == "__main__":
    main()
