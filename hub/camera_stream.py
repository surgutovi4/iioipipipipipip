"""
Eternity Robotics — High-Performance MJPEG Camera Streamer
Streams video from USB Webcam or Raspberry Pi Camera over HTTP for Driver Station.
Compatible with: Raspberry Pi OS (Linux) and Windows.
Default endpoint: http://<IP>:8080/?action=stream
"""

import http.server
import socketserver
import threading
import time
import sys
import os

try:
    import cv2
except ImportError:
    print("❌ Ошибка: OpenCV (cv2) не установлен!")
    print("Установите: pip install opencv-python")
    sys.exit(1)


PORT = 8080
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
FPS = 30
JPEG_QUALITY = 75

class CameraCapture:
    def __init__(self, device_index=0):
        self.device_index = device_index
        self.lock = threading.Lock()
        self.running = True
        self.current_frame = None

        # Открытие камеры
        # На Linux пробуем V4L2 backend, на Windows - DirectShow или дефолтный
        if sys.platform.startswith('linux'):
            self.cap = cv2.VideoCapture(device_index, cv2.CAP_V4L2)
        else:
            self.cap = cv2.VideoCapture(device_index, cv2.CAP_DSHOW)
            if not self.cap.isOpened():
                self.cap = cv2.VideoCapture(device_index)

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
        self.cap.set(cv2.CAP_PROP_FPS, FPS)

        if not self.cap.isOpened():
            print(f"⚠️ Предупреждение: Камера {device_index} не найдена. Пробуем индекс 1...")
            self.cap = cv2.VideoCapture(1)

        if not self.cap.isOpened():
            print("❌ Ошибка: Не удалось открыть камеру!")
        else:
            print(f"✅ Камера успешно открыта (Разрешение: {FRAME_WIDTH}x{FRAME_HEIGHT}, {FPS} FPS)")

        threading.Thread(target=self._capture_loop, daemon=True).start()

    def _capture_loop(self):
        encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY]
        while self.running:
            if self.cap.isOpened():
                ret, frame = self.cap.read()
                if ret and frame is not None:
                    # Сжатие кадра в JPEG
                    ret, jpeg = cv2.imencode('.jpg', frame, encode_param)
                    if ret:
                        with self.lock:
                            self.current_frame = jpeg.tobytes()
            time.sleep(1.0 / FPS)

    def get_frame(self):
        with self.lock:
            return self.current_frame

    def stop(self):
        self.running = False
        if self.cap.isOpened():
            self.cap.release()


camera = None


class StreamHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        # Поддержка стандартных путей стрима для Driver Station
        if self.path in ['/?action=stream', '/stream.mjpg', '/video_feed', '/']:
            self.send_response(200)
            self.send_header('Age', '0')
            self.send_header('Cache-Control', 'no-cache, private')
            self.send_header('Pragma', 'no-cache')
            self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=FRAME')
            self.end_headers()

            try:
                while True:
                    frame = camera.get_frame() if camera else None
                    if frame is not None:
                        self.wfile.write(b'--FRAME\r\n')
                        self.send_header('Content-Type', 'image/jpeg')
                        self.send_header('Content-Length', str(len(frame)))
                        self.end_headers()
                        self.wfile.write(frame)
                        self.wfile.write(b'\r\n')
                    time.sleep(0.033)  # ~30 кадров/сек
            except Exception:
                pass
        elif self.path == '/snapshot':
            frame = camera.get_frame() if camera else None
            if frame is not None:
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Content-Length', str(len(frame)))
                self.end_headers()
                self.wfile.write(frame)
            else:
                self.send_error(503, "Camera Unavailable")
        else:
            self.send_error(404, "Not Found")


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    global camera
    dev = 0
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        dev = int(sys.argv[1])

    camera = CameraCapture(device_index=dev)

    server = ThreadedHTTPServer(('0.0.0.0', PORT), StreamHandler)
    print("=" * 65)
    print("  📹 ETERNITY CAMERA STREAMER — ЗАПУЩЕН")
    print(f"  Порт трансляции: {PORT}")
    print(f"  MJPEG Stream   : http://localhost:{PORT}/?action=stream")
    print("=" * 65)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановка стримера...")
        if camera:
            camera.stop()
        server.server_close()


if __name__ == '__main__':
    main()
