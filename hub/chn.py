import socket
import os
import sys
import time
import subprocess
import threading
import re

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

try:
    import pexpect
    HAS_PEXPECT = True
except ImportError:
    HAS_PEXPECT = False

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'lib'))

from config import (
    HOST, PORT, PROGRAMS_DIR as TARGET_DIR,
    MATCH_LOG_FILE, START_FLAG_FILE,
    WATCHDOG_TIMEOUT_SEC
)
from spi_driver import SPIDriver


_current_process: subprocess.Popen | None = None
_current_program_name = ""
_match_state = "IDLE"
_process_lock = threading.Lock()
_log_file_handle = None

_last_heartbeat_time = time.time()
_last_direct_drive_time = 0.0
_direct_drive_active = False
_station_connected = False
_spi_failsafe_driver = None


def _get_spi_driver():
    global _spi_failsafe_driver
    if _spi_failsafe_driver is None:
        try:
            _spi_failsafe_driver = SPIDriver()
        except Exception:
            _spi_failsafe_driver = None
    return _spi_failsafe_driver


def watchdog_thread():
    global _last_heartbeat_time, _match_state, _last_direct_drive_time, _direct_drive_active, _station_connected
    while True:
        time.sleep(0.05)
        now = time.time()
        with _process_lock:
            is_active = (_current_process is not None and _current_process.poll() is None and _match_state == "RUNNING")

        if is_active:
            # Сторожевой таймер активен только при связи с Driver Station
            if _station_connected and (now - _last_heartbeat_time > WATCHDOG_TIMEOUT_SEC):
                drv = _get_spi_driver()
                if drv:
                    drv.stop()
        elif _direct_drive_active:
            if now - _last_direct_drive_time > WATCHDOG_TIMEOUT_SEC:
                drv = _get_spi_driver()
                if drv:
                    drv.stop()
                _direct_drive_active = False


def get_file_list():
    try:
        if not os.path.exists(TARGET_DIR):
            os.makedirs(TARGET_DIR, exist_ok=True)
        files = sorted(f for f in os.listdir(TARGET_DIR) if f.endswith('.py'))
        return ",".join(files)
    except Exception as e:
        return f"Error: {str(e)}"


def stop_current():
    global _current_process, _match_state, _current_program_name, _log_file_handle, _direct_drive_active
    _direct_drive_active = False
    with _process_lock:
        name = _current_program_name
        if _current_process and _current_process.poll() is None:
            _current_process.terminate()
            try:
                _current_process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                _current_process.kill()

        _current_process = None
        _current_program_name = ""
        _match_state = "IDLE"

        if os.path.exists(START_FLAG_FILE):
            try:
                os.remove(START_FLAG_FILE)
            except Exception:
                pass

        if _log_file_handle:
            try:
                _log_file_handle.close()
            except Exception:
                pass
            _log_file_handle = None

        drv = _get_spi_driver()
        if drv:
            drv.stop()

        return name if name else None


def init_program(filename):
    global _current_process, _match_state, _current_program_name, _log_file_handle

    file_path = os.path.join(TARGET_DIR, filename)
    if not os.path.exists(file_path):
        return "File not found"

    stop_current()

    try:
        _log_file_handle = open(MATCH_LOG_FILE, 'w', encoding='utf-8', buffering=1)
        _log_file_handle.write(f"=== MATCH INIT: {filename} at {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        _log_file_handle.flush()
    except Exception as e:
        print(f"[Hub] Ошибка создания файла логов: {e}")

    if os.path.exists(START_FLAG_FILE):
        try:
            os.remove(START_FLAG_FILE)
        except Exception:
            pass

    with _process_lock:
        try:
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            env["ETERNITY_MATCH_MODE"] = "1"
            _current_process = subprocess.Popen(
                [sys.executable, file_path],
                stdout=_log_file_handle,
                stderr=subprocess.STDOUT,
                env=env
            )
            _current_program_name = filename
            _match_state = "INITIALIZED"
            print(f"[Hub] [INIT] Программа '{filename}' запущена и ожидает СТАРТ.")
            return f"Initialized {filename}"
        except Exception as e:
            return f"Error: {e}"


def start_program():
    global _match_state
    with _process_lock:
        if _current_process and _current_process.poll() is None:
            try:
                with open(START_FLAG_FILE, 'w') as f:
                    f.write("START")
                _match_state = "RUNNING"
                print("[Hub] [START] Сигнал СТАРТ отправлен программе!")
                return "Started"
            except Exception as e:
                return f"Error: {e}"
        return "Not initialized"


def scan_bluetooth_devices():
    try:
        subprocess.run(["bluetoothctl", "--timeout", "4", "scan", "on"], capture_output=True, text=True)
        res = subprocess.run(["bluetoothctl", "devices"], capture_output=True, text=True)
        lines = []
        for line in res.stdout.strip().splitlines():
            parts = line.split(" ", 2)
            if len(parts) >= 3 and parts[0] == "Device":
                mac = parts[1]
                name = parts[2]
                lines.append(f"{mac}|{name}")
        return "\n".join(lines) if lines else "EMPTY"
    except Exception as e:
        return f"Error: {e}"


def pair_bluetooth_device(mac_address):
    if HAS_PEXPECT:
        try:
            child = pexpect.spawn(f"bluetoothctl", encoding='utf-8', timeout=15)
            prompt = r"\][>#]"
            child.expect(prompt)

            child.sendline("power on")
            child.expect(prompt)
            child.sendline("agent on")
            child.expect(prompt)
            child.sendline("default-agent")
            child.expect(prompt)

            child.sendline(f"pair {mac_address}")
            idx = child.expect(["Pairing successful", "Confirm passkey", "Failed", "not available", pexpect.TIMEOUT], timeout=12)
            if idx == 1:
                child.sendline("yes")
                child.expect(["Pairing successful", pexpect.TIMEOUT], timeout=5)

            child.sendline(f"trust {mac_address}")
            child.expect(prompt)
            child.sendline(f"connect {mac_address}")
            child.expect([prompt, pexpect.TIMEOUT], timeout=8)
            child.sendline("quit")

            return f"OK: {mac_address}"
        except Exception as e:
            return f"Error: {e}"
    else:
        try:
            subprocess.run(["bluetoothctl", "pair", mac_address], capture_output=True, timeout=10)
            subprocess.run(["bluetoothctl", "trust", mac_address], capture_output=True, timeout=5)
            res = subprocess.run(["bluetoothctl", "connect", mac_address], capture_output=True, text=True, timeout=10)
            return f"OK: {mac_address}" if res.returncode == 0 else f"WARN: {res.stdout.strip()}"
        except Exception as e:
            return f"Error: {e}"


def get_latest_logs(offset_str):
    try:
        offset = int(offset_str) if offset_str.isdigit() else 0
        if not os.path.exists(MATCH_LOG_FILE):
            return "0|"
        file_size = os.path.getsize(MATCH_LOG_FILE)
        if offset > file_size:
            offset = 0

        with open(MATCH_LOG_FILE, 'r', encoding='utf-8', errors='ignore') as f:
            f.seek(offset)
            content = f.read()
            new_offset = f.tell()
            return f"{new_offset}|{content}"
    except Exception:
        return "0|"


def handle_client(conn, addr):
    global _last_heartbeat_time, _match_state, _station_connected
    try:
        with conn:
            _station_connected = True
            _last_heartbeat_time = time.time()
            data = conn.recv(4096).decode('utf-8').strip()
            if not data:
                return

            if data == "HEARTBEAT":
                _last_heartbeat_time = time.time()
                conn.sendall(b"OK")

            elif data == "GET_LIST":
                conn.sendall(get_file_list().encode('utf-8'))

            elif data.startswith("INIT:"):
                filename = data.split(":", 1)[1].strip()
                res = init_program(filename)
                conn.sendall(res.encode('utf-8'))

            elif data == "START":
                res = start_program()
                conn.sendall(res.encode('utf-8'))

            elif data == "STOP":
                stopped = stop_current()
                msg = f"Stopped {stopped}" if stopped else "Nothing running"
                conn.sendall(msg.encode('utf-8'))

            elif data == "STATUS":
                with _process_lock:
                    if _current_process and _current_process.poll() is None:
                        conn.sendall(f"{_match_state}:{_current_program_name}".encode('utf-8'))
                    else:
                        _match_state = "IDLE"
                        conn.sendall(b"IDLE")

            elif data.startswith("LOGS:"):
                offset = data.split(":", 1)[1].strip()
                logs_data = get_latest_logs(offset)
                conn.sendall(logs_data.encode('utf-8'))

            elif data == "BT_SCAN":
                res = scan_bluetooth_devices()
                conn.sendall(res.encode('utf-8'))

            elif data.startswith("DRIVE:"):
                _last_heartbeat_time = time.time()
                _last_direct_drive_time = time.time()
                _direct_drive_active = True
                payload = data.split(":", 1)[1].strip()
                # Если в данный момент активен OpMode, не перебиваем его SPI шину прямыми пакетами!
                with _process_lock:
                    opmode_active = (_current_process is not None and _current_process.poll() is None and _match_state == "RUNNING")
                if not opmode_active:
                    try:
                        parts = [float(p) for p in payload.replace(':', ',').split(',') if p.strip()]
                        m_vals = [0.0] * 8
                        for idx, val in enumerate(parts[:8]):
                            m_vals[idx] = max(-1.0, min(1.0, val))
                        drv = _get_spi_driver()
                        if drv:
                            drv.send(motors=m_vals)
                    except Exception:
                        pass
                conn.sendall(b"OK")

            elif data.startswith("BT_PAIR:"):
                mac = data.split(":", 1)[1].strip()
                res = pair_bluetooth_device(mac)
                conn.sendall(res.encode('utf-8'))

            else:
                conn.sendall(b"Unknown command")

    except Exception as e:
        pass


def cleanup_non_system_processes():
    """Завершает старые/зависшие не-системные процессы робота (python-скрипты, порты)"""
    my_pid = os.getpid()
    print("[Hub] 🧹 Очистка старых процессов и освобождение портов...")
    killed_any = False
    if os.name != 'nt':
        # 1. Освобождаем TCP порт 65432
        try:
            res_fus = subprocess.run(["fuser", "-k", "-9", f"{PORT}/tcp"], capture_output=True)
            if res_fus.returncode == 0:
                killed_any = True
        except Exception:
            pass

        try:
            # Резервный поиск через lsof, если fuser отсутствует
            res_lsof = subprocess.run(["lsof", "-t", "-i", f":{PORT}"], capture_output=True, text=True)
            if res_lsof.returncode == 0:
                for p_str in res_lsof.stdout.strip().splitlines():
                    if p_str.isdigit() and int(p_str) != my_pid and int(p_str) != os.getppid():
                        try:
                            os.kill(int(p_str), 9)
                            killed_any = True
                        except Exception:
                            pass
        except Exception:
            pass

        # 2. Находим и завершаем другие процессы робота (старые opmode, chn)
        try:
            res = subprocess.run(["pgrep", "-f", "programs/|chn.py"], capture_output=True, text=True)
            if res.returncode == 0:
                for line in res.stdout.strip().splitlines():
                    pid_str = line.strip()
                    if pid_str.isdigit():
                        pid = int(pid_str)
                        if pid != my_pid and pid != os.getppid():
                            try:
                                os.kill(pid, 9)
                                killed_any = True
                            except Exception:
                                pass
        except Exception:
            pass

        # 3. Освобождаем Serial (Arduino, Pinpoint) и SPI от зависших процессов
        try:
            subprocess.run("fuser -k -9 /dev/ttyUSB* /dev/ttyACM* /dev/spidev* 2>/dev/null", shell=True)
        except Exception:
            pass

    if os.path.exists(START_FLAG_FILE):
        try:
            os.remove(START_FLAG_FILE)
        except Exception:
            pass

    if killed_any:
        # Даем ОС время полностью закрыть сокеты и дескрипторы
        time.sleep(0.4)


def start_server():
    cleanup_non_system_processes()

    t_wd = threading.Thread(target=watchdog_thread, daemon=True)
    t_wd.start()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, 'SO_REUSEPORT'):
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except Exception:
                pass

        # Надежная привязка к порту: если порт еще освобождается, ждем до 10 попыток
        bound = False
        for attempt in range(10):
            try:
                s.bind((HOST, PORT))
                bound = True
                break
            except OSError as e:
                if e.errno == 98:  # Address already in use
                    print(f"[Hub] Порт {PORT} освобождается... Попытка {attempt + 1}/10")
                    cleanup_non_system_processes()
                    time.sleep(0.4)
                else:
                    raise

        if not bound:
            s.bind((HOST, PORT))

        s.listen(128)
        print(f"[Hub] Eternity Control Hub 2.0 запущен на порту {PORT}")
        print(f"[Hub] Папка программ: {TARGET_DIR}")
        print(f"[Hub] Watchdog: {int(WATCHDOG_TIMEOUT_SEC*1000)} мс")
        print(f"[Hub] Ожидание подключения Driver Station...")

        while True:
            conn, addr = s.accept()
            t = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
            t.start()


if __name__ == "__main__":
    start_server()
