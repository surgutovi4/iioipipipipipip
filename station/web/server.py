"""
Eternity Driver Station — High-Performance Web Server & Robot Bridge
Bridges the modern Web UI to the Robot Control Hub via raw TCP socket.
"""

import http.server
import socketserver
import socket
import threading
import json
import os
import sys
import time
import urllib.parse
import webbrowser

# Enable UTF-8 console output for Windows
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

PORT = 5050
WEB_DIR = os.path.dirname(os.path.abspath(__file__))
STATION_DIR = os.path.dirname(WEB_DIR)
PROJECT_ROOT = os.path.dirname(STATION_DIR)
PROGRAMS_DIR = os.path.join(PROJECT_ROOT, 'programs')
CONF_FILE = os.path.join(STATION_DIR, 'network_conf.json')


class RobotBridge:
    def __init__(self):
        self.lock = threading.Lock()
        self.conf = self.load_config()
        self.robot_ip = self.conf.get("robot_ip", "10.42.0.1")
        self.port = int(self.conf.get("port", 65432))

        self.is_connected = False
        self.ping_ms = 0
        self.phase = 0  # 0: IDLE, 1: AUTO_INIT, 2: AUTO_RUN, 3: TELEOP_INIT, 4: TELEOP_RUN
        self.auto_file = ""
        self.teleop_file = ""
        self.camera_url = self.conf.get("camera_url", f"http://{self.robot_ip}:8080/?action=stream")

        self.timer_seconds = 0
        self.timer_running = False

        self.logs_buffer = []
        self.log_offset = 0
        self.running = True

        # Start background threads
        threading.Thread(target=self._heartbeat_loop, daemon=True).start()
        threading.Thread(target=self._logs_loop, daemon=True).start()
        threading.Thread(target=self._status_monitor_loop, daemon=True).start()
        threading.Thread(target=self._timer_loop, daemon=True).start()

    def load_config(self):
        if os.path.exists(CONF_FILE):
            try:
                with open(CONF_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[Bridge] Ошибка чтения конфига: {e}")
        return {"robot_ip": "10.42.0.1", "port": 65432}

    def save_config(self, ip, port, camera_url=None):
        with self.lock:
            self.robot_ip = str(ip).strip()
            self.port = int(port)
            if camera_url is not None:
                self.camera_url = str(camera_url).strip()
            self.conf = {
                "robot_ip": self.robot_ip,
                "port": self.port,
                "camera_url": self.camera_url
            }
            try:
                with open(CONF_FILE, 'w', encoding='utf-8') as f:
                    json.dump(self.conf, f, indent=2)
                print(f"[Bridge] Конфиг сохранен: {self.robot_ip}:{self.port}, camera={self.camera_url}")
                return True
            except Exception as e:
                print(f"[Bridge] Ошибка сохранения конфига: {e}")
                return False

    def send_command(self, cmd: str, timeout: float = 2.0) -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                s.connect((self.robot_ip, self.port))
                s.sendall(cmd.encode('utf-8'))
                res = s.recv(16384).decode('utf-8', errors='replace')
                return res
        except Exception:
            return "ERR_CONN"

    def _heartbeat_loop(self):
        while self.running:
            start = time.time()
            res = self.send_command("HEARTBEAT", timeout=0.35)
            elapsed = (time.time() - start) * 1000.0

            if res == "OK":
                self.is_connected = True
                self.ping_ms = max(1, int(elapsed))
            else:
                self.is_connected = False
                self.ping_ms = 0
            time.sleep(0.12)

    def _logs_loop(self):
        while self.running:
            if self.is_connected and self.phase != 0:
                res = self.send_command(f"LOGS:{self.log_offset}", timeout=0.6)
                if res and res != "ERR_CONN" and "|" in res:
                    new_offset_str, chunk = res.split("|", 1)
                    if new_offset_str.isdigit():
                        self.log_offset = int(new_offset_str)
                    if chunk:
                        with self.lock:
                            self.logs_buffer.append(chunk)
            time.sleep(0.2)

    def _status_monitor_loop(self):
        while self.running:
            if self.is_connected and self.phase == 2:
                res = self.send_command("STATUS", timeout=0.5)
                if res == "IDLE":
                    # Autonomous finished on robot, auto-transition to Teleop
                    self.auto_transition_to_teleop()
            time.sleep(0.4)

    def _timer_loop(self):
        while self.running:
            if self.timer_running and self.timer_seconds > 0:
                time.sleep(1.0)
                self.timer_seconds -= 1
                if self.timer_seconds <= 0:
                    self.timer_running = False
                    if self.phase == 2:
                        self.auto_transition_to_teleop()
            else:
                time.sleep(0.2)

    def start_timer(self, seconds: int):
        self.timer_seconds = seconds
        self.timer_running = True

    def auto_transition_to_teleop(self):
        print("[Bridge] Автоном завершен! Переход в TeleOp...")
        with self.lock:
            self.logs_buffer.append("\n> 🏁 АВТОНОМ ЗАВЕРШЕН! Автоматическая подготовка TeleOp...\n")
        if self.teleop_file and self.teleop_file != "[Нет]":
            res = self.send_command(f"INIT:{self.teleop_file}")
            with self.lock:
                self.logs_buffer.append(f"> Ответ робота: {res}\n")
            self.phase = 3
            self.start_timer(120)
        else:
            self.phase = 0
            self.timer_running = False

    def get_local_fallback_programs(self):
        files = []
        if os.path.exists(PROGRAMS_DIR):
            for f in os.listdir(PROGRAMS_DIR):
                if f.endswith('.py') and not f.startswith('__'):
                    files.append(f)
        return files or ["auto_example.py", "teleop_mecanum.py"]


bridge = RobotBridge()


class DriverStationHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        super().end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == '/api/status':
            self.send_json_response({
                "connected": bridge.is_connected,
                "ping_ms": bridge.ping_ms,
                "robot_ip": bridge.robot_ip,
                "port": bridge.port,
                "camera_url": bridge.camera_url,
                "phase": bridge.phase,
                "timer_seconds": bridge.timer_seconds,
                "timer_running": bridge.timer_running,
                "auto_file": bridge.auto_file,
                "teleop_file": bridge.teleop_file
            })
        elif path == '/api/programs':
            # Try to get from robot first
            res = bridge.send_command("GET_LIST", timeout=1.2)
            files = []
            source = "robot"
            if res and res != "ERR_CONN" and not res.startswith("Error"):
                files = [f.strip() for f in res.split(",") if f.strip()]
            
            # If robot unreachable or returned empty, fallback to local directory
            if not files:
                files = bridge.get_local_fallback_programs()
                source = "local"

            auto_files = ["[Нет]"] + [f for f in files if "auto" in f.lower()]
            teleop_files = [f for f in files if "teleop" in f.lower()] or files

            self.send_json_response({
                "source": source,
                "all_programs": files,
                "auto_programs": auto_files if len(auto_files) > 1 else ["[Нет]"] + files,
                "teleop_programs": teleop_files
            })
        elif path == '/api/logs':
            query = urllib.parse.parse_qs(parsed.query)
            try:
                client_offset = int(query.get('offset', ['0'])[0])
            except ValueError:
                client_offset = 0

            with bridge.lock:
                new_logs = "".join(bridge.logs_buffer[client_offset:])
                total_count = len(bridge.logs_buffer)

            self.send_json_response({
                "offset": total_count,
                "logs": new_logs
            })
        else:
            # Serve normal static file
            super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else "{}"

        try:
            body = json.loads(post_data) if post_data else {}
        except Exception:
            body = {}

        if path == '/api/command':
            cmd = body.get('command', '')
            timeout = float(body.get('timeout', 3.0))
            if not cmd:
                self.send_json_response({"status": "error", "message": "Command empty"}, 400)
                return

            res = bridge.send_command(cmd, timeout=timeout)
            # Log command execution
            with bridge.lock:
                bridge.logs_buffer.append(f"> [{cmd}] -> {res}\n")

            self.send_json_response({"status": "ok", "response": res})

        elif path == '/api/action':
            # Higher level match actions: init, start, stop, estop
            action = body.get('action', '')
            auto_file = body.get('auto_file', '')
            teleop_file = body.get('teleop_file', '')

            if auto_file:
                bridge.auto_file = auto_file
            if teleop_file:
                bridge.teleop_file = teleop_file

            has_auto = bridge.auto_file and bridge.auto_file != "[Нет]"

            if action == 'INIT':
                target = bridge.auto_file if has_auto else bridge.teleop_file
                with bridge.lock:
                    bridge.logs_buffer.append(f"> [INIT] Подготовка программы: {target}...\n")
                res = bridge.send_command(f"INIT:{target}")
                with bridge.lock:
                    bridge.logs_buffer.append(f"> Ответ робота: {res}\n")

                if "Error" not in res and res != "ERR_CONN":
                    bridge.phase = 1 if has_auto else 3
                self.send_json_response({"status": "ok", "phase": bridge.phase, "response": res})

            elif action == 'START_AUTO':
                with bridge.lock:
                    bridge.logs_buffer.append("> [START] СТАРТ АВТОНОМНОГО ПЕРИОДА (30 сек)!\n")
                res = bridge.send_command("START")
                with bridge.lock:
                    bridge.logs_buffer.append(f"> Ответ робота: {res}\n")
                if res == "Started" or res == "OK":
                    bridge.phase = 2
                    bridge.start_timer(30)
                self.send_json_response({"status": "ok", "phase": bridge.phase, "response": res})

            elif action == 'STOP_AUTO':
                with bridge.lock:
                    bridge.logs_buffer.append("> [STOP] АВТОНОМ ОСТАНОВЛЕН ВРУЧНУЮ.\n")
                bridge.send_command("STOP")
                bridge.auto_transition_to_teleop()
                self.send_json_response({"status": "ok", "phase": bridge.phase})

            elif action == 'START_TELEOP':
                with bridge.lock:
                    bridge.logs_buffer.append("> [START] СТАРТ TELEOP ПЕРИОДА (120 сек)!\n")
                res = bridge.send_command("START")
                with bridge.lock:
                    bridge.logs_buffer.append(f"> Ответ робота: {res}\n")
                if res == "Started" or res == "OK":
                    bridge.phase = 4
                    bridge.start_timer(120)
                self.send_json_response({"status": "ok", "phase": bridge.phase, "response": res})

            elif action == 'STOP_MATCH' or action == 'ESTOP':
                bridge.timer_running = False
                bridge.timer_seconds = 0
                bridge.phase = 0
                with bridge.lock:
                    bridge.logs_buffer.append("> 🛑 [STOP] ПОЛНАЯ АВАРИЙНАЯ ОСТАНОВКА РОБОТА!\n")
                res = bridge.send_command("STOP")
                with bridge.lock:
                    bridge.logs_buffer.append(f"> Ответ робота: {res}\n")
                self.send_json_response({"status": "ok", "phase": bridge.phase, "response": res})

            else:
                self.send_json_response({"status": "error", "message": f"Unknown action: {action}"}, 400)

        elif path == '/api/config':
            ip = body.get('robot_ip', bridge.robot_ip)
            port = body.get('port', bridge.port)
            cam = body.get('camera_url', bridge.camera_url)
            ok = bridge.save_config(ip, port, cam)
            self.send_json_response({
                "status": "ok" if ok else "error",
                "robot_ip": bridge.robot_ip,
                "port": bridge.port,
                "camera_url": bridge.camera_url
            })

        elif path == '/api/clear_logs':
            with bridge.lock:
                bridge.logs_buffer.clear()
            self.send_json_response({"status": "ok"})

        else:
            self.send_json_response({"status": "error", "message": "Endpoint not found"}, 404)

    def send_json_response(self, data, code=200):
        payload = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main():
    os.chdir(WEB_DIR)
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), DriverStationHandler) as httpd:
        url = f"http://localhost:{PORT}/index.html"
        print("=" * 65)
        print("  ⚡ ETERNITY DRIVER STATION 2.0 — MODERN WEB EDITION")
        print(f"  Web Interface : {url}")
        print(f"  Robot Target  : {bridge.robot_ip}:{bridge.port}")
        print("=" * 65)

        try:
            webbrowser.open(url)
        except Exception:
            pass

        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[DS Web Server] Сервер остановлен.")
            bridge.running = False


if __name__ == "__main__":
    main()
