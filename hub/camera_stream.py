"""
Eternity Robotics — High-Performance MJPEG Camera Streamer
Streams video from USB Webcam over HTTP for Driver Station or Laptop Browser.
Auto-detects USB camera plugged into ANY port with hot-plug support.
Default endpoint: http://<IP>:8080/
"""

import sys
import os
import time

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from camera import CameraServer


# ==============================================================================
# 🎯 НАСТРОЙКИ КАМЕРЫ И ПРИЦЕЛА (АВТОНОМНЫЙ СТРИМ)
# ==============================================================================
CAMERA_PORT = 8080             # Порт трансляции (http://<IP>:8080)
CAMERA_FLIP_180 = True         # ПЕРЕВОРОТ НА 180° (True = камера перевернута физически)

CROSSHAIR_ENABLED = True       # Показывать прицел: True / False
CROSSHAIR_SCALE = 1.0          # Размер прицела (1.0 = обычный, >1 крупнее, <1 меньше)
CROSSHAIR_OFFSET_X = 0         # Смещение по X от центра (+ вправо, - влево, 0 = ровно середина)
CROSSHAIR_OFFSET_Y = 0         # Смещение по Y от центра (+ вниз, - вверх, 0 = ровно середина)
# ==============================================================================


def main():
    port = CAMERA_PORT
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])

    server = CameraServer(
        port=port,
        flip_180=CAMERA_FLIP_180,
        crosshair_enabled=CROSSHAIR_ENABLED,
        crosshair_scale=CROSSHAIR_SCALE,
        crosshair_offset_x=CROSSHAIR_OFFSET_X,
        crosshair_offset_y=CROSSHAIR_OFFSET_Y,
    ).start()

    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\nОстановка стримера...")
        server.stop()


if __name__ == '__main__':
    main()
