"""
Eternity Robotics — Camera Streaming Library
Автоматический поиск USB-камеры в любом порту и трансляция чистого видеопотока через HTTP.
Подходит для просмотра с ноутбука, смартфона или Driver Station.
"""

import os
import sys
import time
import socket
import threading
import http.server
import socketserver
from typing import Optional, Tuple, List, Union

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# Отключение лишних предупреждений OpenCV и libjpeg в терминале
os.environ["OPENCV_LOG_LEVEL"] = "OFF"
os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "-8"
os.environ["OPENCV_VIDEOIO_PRIORITY_MSMF"] = "0"


def _suppress_c_stderr():
    """
    Подавляет вывод спама на уровне C-библиотек (libjpeg / libjpeg-turbo / v4l2 backend),
    такой как: 'Corrupt JPEG data: X extraneous bytes before marker 0xXX',
    при этом аккуратно сохраняя стандартный вывод ошибок Python (sys.stderr, трейсбеки).
    """
    try:
        if not getattr(sys, '_c_stderr_silenced', False):
            # Дублируем текущий дескриптор stderr для Python
            orig_stderr_fd = os.dup(2)
            sys.stderr = open(orig_stderr_fd, 'w', encoding='utf-8', buffering=1, errors='replace')

            # C-уровень (дескриптор 2) направляем в devnull
            devnull_fd = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull_fd, 2)
            os.close(devnull_fd)
            sys._c_stderr_silenced = True
    except Exception:
        pass


_suppress_c_stderr()

try:
    import cv2
    import numpy as np
    HAS_OPENCV = True
    try:
        cv2.setLogLevel(0)
    except Exception:
        pass
except ImportError:
    HAS_OPENCV = False


def _get_local_ips() -> List[str]:
    """Возвращает список доступных сетевых IP-адресов робота."""
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        outbound = s.getsockname()[0]
        if not outbound.startswith('127.'):
            ips.add(outbound)
        s.close()
    except Exception:
        pass

    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith('127.'):
                ips.add(ip)
    except Exception:
        pass

    # Стандартный IP точки доступа Raspberry Pi
    if sys.platform.startswith('linux') and not ips:
        ips.add('10.42.0.1')

    return sorted(list(ips))


def list_usb_camera_candidates() -> List[Union[str, int]]:
    """
    Возвращает список видеоустройств для проверки.
    Сначала проверяются USB-устройства, затем остальные видеоузлы.
    """
    candidates = []

    if sys.platform.startswith('linux'):
        # 1. Поиск в /dev/v4l/by-id (симлинки udev для USB-камер)
        by_id_dir = "/dev/v4l/by-id"
        if os.path.isdir(by_id_dir):
            try:
                for fname in sorted(os.listdir(by_id_dir)):
                    full_path = os.path.join(by_id_dir, fname)
                    # index0 обычно отвечает за захват видео, index1 - за метаданные
                    if "index0" in fname:
                        candidates.insert(0, full_path)
                    else:
                        candidates.append(full_path)
            except Exception:
                pass

        # 2. Поиск в /dev/v4l/by-path (поиск по физическим портам USB)
        by_path_dir = "/dev/v4l/by-path"
        if os.path.isdir(by_path_dir):
            try:
                for fname in sorted(os.listdir(by_path_dir)):
                    if "usb" in fname.lower():
                        full_path = os.path.join(by_path_dir, fname)
                        if "index0" in fname:
                            if full_path not in candidates:
                                candidates.insert(0, full_path)
                        elif full_path not in candidates:
                            candidates.append(full_path)
            except Exception:
                pass

        # 3. Поиск через /sys/class/video4linux
        sys_v4l = "/sys/class/video4linux"
        if os.path.isdir(sys_v4l):
            try:
                for entry in sorted(os.listdir(sys_v4l)):
                    if not entry.startswith("video"):
                        continue
                    node = f"/dev/{entry}"
                    sys_entry = os.path.join(sys_v4l, entry)

                    # Фильтр системных кодеков Raspberry Pi (bcm2835, unicam, rpivid, isp)
                    name_file = os.path.join(sys_entry, "name")
                    dev_name = ""
                    if os.path.isfile(name_file):
                        try:
                            with open(name_file, "r") as f:
                                dev_name = f.read().strip().lower()
                        except Exception:
                            pass

                    if any(x in dev_name for x in ["codec", "isp", "unicam", "rpivid"]):
                        continue

                    # Проверка symlink 'device' на наличие 'usb'
                    is_usb = False
                    dev_link = os.path.join(sys_entry, "device")
                    if os.path.islink(dev_link):
                        try:
                            target = os.readlink(dev_link).lower()
                            if "usb" in target:
                                is_usb = True
                        except Exception:
                            pass

                    if is_usb or "usb" in dev_name:
                        if node not in candidates:
                            candidates.insert(0, node)
                    elif node not in candidates:
                        candidates.append(node)
            except Exception:
                pass

        # 4. Резервный перебор стандартных /dev/video* (четные узлы первыми)
        for i in [0, 2, 4, 6, 1, 3, 5, 7, 8, 9, 10]:
            p = f"/dev/video{i}"
            if os.path.exists(p) and p not in candidates:
                candidates.append(p)

        # Резервные числовые индексы
        for i in range(6):
            if i not in candidates:
                candidates.append(i)

    elif sys.platform.startswith('win'):
        # На Windows перебираем DirectShow индексы 0..5
        candidates = list(range(6))
    else:
        candidates = list(range(6))

    return candidates


def _probe_and_open(dev: Union[str, int], width: int, height: int, fps: int) -> Tuple[Optional[any], Optional[Union[str, int]]]:
    """
    Пытается открыть устройство и прочитать тестовый кадр.
    Если камера успешно выдает кадры, возвращает (cap, dev).
    """
    if not HAS_OPENCV:
        return None, None

    cap = None
    try:
        if sys.platform.startswith('linux'):
            cap = cv2.VideoCapture(dev, cv2.CAP_V4L2)
            if not cap.isOpened():
                cap = cv2.VideoCapture(dev)
        elif sys.platform.startswith('win'):
            cap = cv2.VideoCapture(dev, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap = cv2.VideoCapture(dev)
        else:
            cap = cv2.VideoCapture(dev)

        if not cap.isOpened():
            return None, None

        # Настройка камеры
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        # Проверка получения реального кадра
        ret, frame = cap.read()
        if ret and frame is not None and frame.size > 0:
            return cap, dev

        cap.release()
        return None, None
    except Exception:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass
        return None, None


HTML_PLAYER = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>Robot Camera Feed</title>
  <style>
    * {
      margin: 0;
      padding: 0;
      box-sizing: border-box;
    }
    html, body {
      width: 100%;
      height: 100%;
      background-color: #000;
      overflow: hidden;
      display: flex;
      justify-content: center;
      align-items: center;
    }
    img {
      max-width: 100%;
      max-height: 100%;
      width: auto;
      height: auto;
      object-fit: contain;
      display: block;
      user-select: none;
      -webkit-user-select: none;
    }
  </style>
</head>
<body>
  <img id="stream" src="/stream.mjpg" alt="Camera Stream">
  <script>
    const img = document.getElementById('stream');
    img.onerror = function() {
      setTimeout(function() {
        img.src = '/stream.mjpg?t=' + Date.now();
      }, 1000);
    };
  </script>
</body>
</html>
"""


class _ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _CameraHTTPHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Подавление спама HTTP-запросов в терминал
        pass

    def do_GET(self):
        server: CameraServer = self.server.camera_server

        # 1. Потоковое вещание MJPEG
        if self.path in ['/stream.mjpg', '/stream', '/video_feed'] or 'action=stream' in self.path:
            self.send_response(200)
            self.send_header('Age', '0')
            self.send_header('Cache-Control', 'no-cache, private, no-store, must-revalidate')
            self.send_header('Pragma', 'no-cache')
            self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=FRAME')
            self.end_headers()

            try:
                frame_delay = 1.0 / max(1, server.fps)
                while server.is_running:
                    frame = server.get_jpeg()
                    if frame is not None:
                        self.wfile.write(b'--FRAME\r\n')
                        self.send_header('Content-Type', 'image/jpeg')
                        self.send_header('Content-Length', str(len(frame)))
                        self.end_headers()
                        self.wfile.write(frame)
                        self.wfile.write(b'\r\n')
                    time.sleep(frame_delay)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, socket.error):
                pass
            except Exception:
                pass

        # 2. Одиночный снимок JPEG
        elif self.path in ['/snapshot', '/snapshot.jpg', '/shot.jpg']:
            frame = server.get_jpeg()
            if frame is not None:
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Content-Length', str(len(frame)))
                self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
                self.end_headers()
                self.wfile.write(frame)
            else:
                self.send_error(503, "Camera Unavailable")

        # 3. Чистый полноэкранный вид камеры без лишних элементов
        elif self.path in ['/', '/index.html']:
            accept = self.headers.get('Accept', '')
            if 'multipart/x-mixed-replace' in accept:
                self.path = '/stream.mjpg'
                self.do_GET()
                return

            data = HTML_PLAYER.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
            self.end_headers()
            self.wfile.write(data)

        else:
            self.send_error(404, "Not Found")


class CameraServer:
    """
    Высокопроизводительный сервер потокового вещания для USB-камеры робота.

    Особенности:
      - Автоматическое обнаружение камеры при подключении в ЛЮБОЙ USB-порт.
      - Автоматическое переподключение (hotplug): если камеру выдернуть и вставить снова.
      - Веб-страница без лишних элементов (чисто изображение с камеры на черном фоне).
      - Поддержка стандартов /stream.mjpg и /?action=stream (совместимо с Driver Station и браузерами).
    """

    def __init__(
        self,
        port: int = 8080,
        width: int = 640,
        height: int = 480,
        fps: int = 30,
        quality: int = 70,
        host: str = '0.0.0.0',
        auto_detect: bool = True,
        device: Optional[Union[str, int]] = None,
        flip_180: bool = False,
        flip_v: bool = False,
        flip_h: bool = False,
        crosshair_enabled: bool = True,
        crosshair_scale: float = 1.0,
        crosshair_offset_x: int = 0,
        crosshair_offset_y: int = 0,
        crosshair_x: Optional[int] = None,
        crosshair_y: Optional[int] = None,
        crosshair_color: Tuple[int, int, int] = (0, 0, 255)
    ):
        _suppress_c_stderr()
        self.port = port
        self.width = width
        self.height = height
        self.fps = fps
        self.quality = quality
        self.host = host
        self.auto_detect = auto_detect
        self.preferred_device = device

        # Настройки переворота изображения
        self.flip_180 = bool(flip_180)
        self.flip_v = bool(flip_v)
        self.flip_h = bool(flip_h)

        # Настройки прицела
        self.crosshair_enabled = bool(crosshair_enabled)
        self.crosshair_scale = max(0.1, float(crosshair_scale))
        self.crosshair_offset_x = int(crosshair_offset_x)
        self.crosshair_offset_y = int(crosshair_offset_y)
        self.crosshair_x = crosshair_x
        self.crosshair_y = crosshair_y
        self.crosshair_color = crosshair_color

        self.is_running = False
        self.is_connected = False
        self.current_device: Optional[Union[str, int]] = None

        self._lock = threading.Lock()
        self._latest_jpeg: Optional[bytes] = None
        self._cap = None

        self._capture_thread: Optional[threading.Thread] = None
        self._http_server: Optional[_ThreadedHTTPServer] = None
        self._http_thread: Optional[threading.Thread] = None

        # Создание базового изображения-заглушки
        self._placeholder_jpeg = self._create_placeholder(
            title="ETERNITY ROBOT CAMERA",
            subtitle="Searching for USB camera...",
            hint="Plug camera into ANY USB port"
        )
        self._latest_jpeg = self._placeholder_jpeg

    def set_flip(self, flip_180: bool = True, flip_v: bool = False, flip_h: bool = False) -> 'CameraServer':
        """Настройка переворота ориентации изображения."""
        self.flip_180 = bool(flip_180)
        self.flip_v = bool(flip_v)
        self.flip_h = bool(flip_h)
        return self

    def set_flip_180(self, flip: bool = True) -> 'CameraServer':
        """Переключение переворота камеры на 180° (вверх ногами)."""
        self.flip_180 = bool(flip)
        return self

    def set_crosshair(
        self,
        enabled: bool = True,
        scale: float = 1.0,
        offset_x: int = 0,
        offset_y: int = 0,
        x: Optional[int] = None,
        y: Optional[int] = None,
        color: Tuple[int, int, int] = (0, 0, 255)
    ) -> 'CameraServer':
        """
        Настройка прицела робота:
        :param enabled: Включить/выключить прицел (True/False)
        :param scale: Масштаб прицела (1.0 = стандартный, >1 больше, <1 меньше)
        :param offset_x: Смещение по X от центра (+ вправо, - влево, 0 = ровно середина)
        :param offset_y: Смещение по Y от центра (+ вниз, - вверх, 0 = ровно середина)
        :param x: Точная координата X (если None, используется центр + offset_x)
        :param y: Точная координата Y (если None, используется центр + offset_y)
        :param color: Цвет прицела (по умолчанию BGR красный: (0, 0, 255))
        """
        self.crosshair_enabled = bool(enabled)
        self.crosshair_scale = max(0.1, float(scale))
        self.crosshair_offset_x = int(offset_x)
        self.crosshair_offset_y = int(offset_y)
        self.crosshair_x = x
        self.crosshair_y = y
        self.crosshair_color = color
        return self

    def _draw_crosshair(self, frame: np.ndarray) -> None:
        """
        Отрисовка прицела: небольшой красный круг полужирный/полутонкий с полужирной точкой внутри.
        Не перекрывает обзор, масштабируется через crosshair_scale, располагается по центру или смещению.
        """
        if not HAS_OPENCV or frame is None:
            return

        try:
            h, w = frame.shape[:2]

            # Вычисление координат центра прицела
            if self.crosshair_x is not None:
                cx = int(self.crosshair_x)
            else:
                cx = (w // 2) + int(self.crosshair_offset_x)

            if self.crosshair_y is not None:
                cy = int(self.crosshair_y)
            else:
                cy = (h // 2) + int(self.crosshair_offset_y)

            # Ограничение границ кадра
            cx = max(0, min(w - 1, cx))
            cy = max(0, min(h - 1, cy))

            # Размеры прицела с масштабированием
            scale = max(0.1, float(self.crosshair_scale))
            radius = max(3, int(round(18 * scale)))
            thickness = max(1, int(round(2 * scale)))
            dot_radius = max(1, int(round(3 * scale)))

            color = self.crosshair_color

            # 1. Внешний красный круг (полужирный полутонкий, сглаженный LINE_AA)
            cv2.circle(frame, (cx, cy), radius, color, thickness, lineType=cv2.LINE_AA)

            # 2. Полужирная красная точка в центре
            cv2.circle(frame, (cx, cy), dot_radius, color, -1, lineType=cv2.LINE_AA)
        except Exception:
            pass

    def _create_placeholder(self, title: str, subtitle: str, hint: str) -> bytes:
        """Создает резервный JPEG-кадр при отсутствии подключенной камеры."""
        if not HAS_OPENCV:
            return b""
        frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)

        # Рисуем рамку и стильный статус
        cv2.rectangle(frame, (20, 20), (self.width - 20, self.height - 20), (40, 40, 40), 2)
        cv2.putText(frame, title, (int(self.width * 0.18), int(self.height * 0.38)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 215, 255), 2, cv2.LINE_AA)
        cv2.putText(frame, subtitle, (int(self.width * 0.20), int(self.height * 0.50)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (220, 220, 220), 1, cv2.LINE_AA)
        cv2.putText(frame, hint, (int(self.width * 0.17), int(self.height * 0.62)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (140, 140, 140), 1, cv2.LINE_AA)

        _, enc = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
        return enc.tobytes()

    def _find_and_open_camera(self) -> Tuple[Optional[any], Optional[Union[str, int]]]:
        """Ищет камеру в любом USB порту и открывает её."""
        candidates = []
        if self.preferred_device is not None:
            candidates.append(self.preferred_device)

        if self.auto_detect:
            for c in list_usb_camera_candidates():
                if c not in candidates:
                    candidates.append(c)

        for dev in candidates:
            cap, dev_name = _probe_and_open(dev, self.width, self.height, self.fps)
            if cap is not None:
                return cap, dev_name

        return None, None

    def _capture_loop(self):
        """Фоновый цикл захвата кадров и автоматического переподключения USB."""
        _suppress_c_stderr()
        consecutive_errors = 0
        encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), self.quality]

        while self.is_running:
            # Если камера не открыта — ищем её
            if self._cap is None or not self._cap.isOpened():
                with self._lock:
                    self.is_connected = False
                    self.current_device = None
                    self._latest_jpeg = self._placeholder_jpeg

                cap, dev_name = self._find_and_open_camera()
                if cap is not None:
                    self._cap = cap
                    self.current_device = dev_name
                    consecutive_errors = 0
                    with self._lock:
                        self.is_connected = True
                    print(f"[Camera] [OK] USB-камера обнаружена и подключена: {dev_name} ({self.width}x{self.height} @ {self.fps}fps)")
                else:
                    time.sleep(1.0)
                    continue

            # Захват кадра с активной камеры
            try:
                ret, frame = self._cap.read()
                if not ret or frame is None or frame.size == 0:
                    consecutive_errors += 1
                    if consecutive_errors >= 8:
                        print(f"[Camera] [!] Потерян сигнал с USB-камеры ({self.current_device}). Автопоиск во всех портах...")
                        try:
                            self._cap.release()
                        except Exception:
                            pass
                        self._cap = None
                    time.sleep(0.05)
                    continue

                consecutive_errors = 0

                # 1. Переворот изображения (если камера перевернута на 180° физически)
                if self.flip_180:
                    frame = cv2.rotate(frame, cv2.ROTATE_180)
                elif self.flip_v and self.flip_h:
                    frame = cv2.flip(frame, -1)
                elif self.flip_v:
                    frame = cv2.flip(frame, 0)
                elif self.flip_h:
                    frame = cv2.flip(frame, 1)

                # 2. Отрисовка прицела (аккуратный красный круг с полужирной точкой)
                if self.crosshair_enabled:
                    self._draw_crosshair(frame)

                # 3. Сжатие кадра в JPEG
                ret_enc, jpeg_data = cv2.imencode('.jpg', frame, encode_params)
                if ret_enc and jpeg_data is not None:
                    with self._lock:
                        self._latest_jpeg = jpeg_data.tobytes()

            except Exception as e:
                print(f"[Camera] Ошибка чтения кадра: {e}")
                try:
                    self._cap.release()
                except Exception:
                    pass
                self._cap = None
                time.sleep(0.2)

            time.sleep(1.0 / max(1, self.fps))

    def get_jpeg(self) -> Optional[bytes]:
        """Возвращает последний захваченный JPEG-кадр."""
        with self._lock:
            return self._latest_jpeg

    def start(self) -> 'CameraServer':
        """Запускает захват видео и HTTP веб-сервер в фоновых потоках."""
        if self.is_running:
            return self

        if not HAS_OPENCV:
            print("[Camera] [ERR] Ошибка: OpenCV (cv2) не установлен!")
            print("   Установите: pip install opencv-python")
            return self

        self.is_running = True

        # Запуск фонового захвата кадров
        self._capture_thread = threading.Thread(target=self._capture_loop, name="CameraCaptureThread", daemon=True)
        self._capture_thread.start()

        # Запуск HTTP сервера
        try:
            self._http_server = _ThreadedHTTPServer((self.host, self.port), _CameraHTTPHandler)
            self._http_server.camera_server = self
            self._http_thread = threading.Thread(target=self._http_server.serve_forever, name="CameraHTTPThread", daemon=True)
            self._http_thread.start()

            local_ips = _get_local_ips()
            print("=" * 70)
            print("  [CAMERA] ETERNITY ROBOT CAMERA STREAMER -- ЗАПУЩЕН")
            print(f"  Порт сервера   : {self.port}")
            print(f"  Переворот 180° : {'ВКЛЮЧЕН (180°)' if self.flip_180 else 'ВЫКЛЮЧЕН'}")
            print(f"  Прицел         : {'ВКЛЮЧЕН (масштаб: ' + str(self.crosshair_scale) + ', смещение: ' + str(self.crosshair_offset_x) + ',' + str(self.crosshair_offset_y) + ')' if self.crosshair_enabled else 'ВЫКЛЮЧЕН'}")
            print("  Автопоиск USB  : АКТИВЕН во всех портах (любой USB-разъем)")
            print("  Просмотр с ноутбука в браузере (чистый вид камеры):")
            for ip in local_ips:
                print(f"    -> http://{ip}:{self.port}")
            print(f"  Прямой MJPEG : http://<IP_МАЛИНКИ>:{self.port}/stream.mjpg")
            print("=" * 70)

        except Exception as e:
            print(f"[Camera] [ERR] Не удалось запустить HTTP-сервер на порту {self.port}: {e}")

        return self

    def stop(self):
        """Останавливает сервер и освобождает ресурсы камеры."""
        self.is_running = False

        if self._http_server is not None:
            try:
                self._http_server.shutdown()
                self._http_server.server_close()
            except Exception:
                pass
            self._http_server = None

        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None

        print("[Camera] Сервер камеры остановлен, ресурсы освобождены.")

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()


def start_camera_server(port: int = 8080, **kwargs) -> CameraServer:
    """Удобный хелпер для запуска сервера камеры одной строкой."""
    server = CameraServer(port=port, **kwargs)
    return server.start()


if __name__ == '__main__':
    port = 8080
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])

    server = CameraServer(port=port).start()
    print("\nНажмите Ctrl+C для завершения работы...")
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\nОстановка...")
        server.stop()
