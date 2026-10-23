import http.server
import socketserver
import webbrowser
import os
import sys
import json
import urllib.parse

# Настройка UTF-8 для Windows консоли
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

PORT = 8080
DASHBOARD_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DASHBOARD_DIR)
PROGRAMS_DIR = os.path.join(PROJECT_ROOT, 'programs')


class DashboardHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DASHBOARD_DIR, **kwargs)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == '/api/save_program':
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length)
            try:
                data = json.loads(post_data.decode('utf-8'))
                filename = data.get('filename', 'auto_generated.py').strip()
                code = data.get('code', '')

                if not filename.endswith('.py'):
                    filename += '.py'

                # Безопасное сохранение в папку programs/
                os.makedirs(PROGRAMS_DIR, exist_ok=True)
                target_path = os.path.join(PROGRAMS_DIR, os.path.basename(filename))

                with open(target_path, 'w', encoding='utf-8') as f:
                    f.write(code)

                response = {"status": "ok", "message": f"Файл сохранен: programs/{os.path.basename(filename)}"}
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
                print(f"[Dashboard API] [OK] Программа сохранена: {target_path}")

            except Exception as e:
                response = {"status": "error", "message": str(e)}
                self.send_response(500)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()


def main():
    os.chdir(DASHBOARD_DIR)
    # Позволяет перезапускать сервер без ожидания TIME_WAIT
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), DashboardHandler) as httpd:
        url = f"http://localhost:{PORT}/index.html"
        print("=" * 65)
        print("  FTC Dashboard — PedroLib Autonomous Studio")
        print(f"  Web Interface: {url}")
        print(f"  Autonomous Programs Directory: {PROGRAMS_DIR}")
        print("=" * 65)

        try:
            webbrowser.open(url)
        except Exception:
            pass

        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[Dashboard] Сервер остановлен.")


if __name__ == "__main__":
    main()
