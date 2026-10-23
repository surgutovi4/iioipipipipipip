import os

HOST = '0.0.0.0'
PORT = 65432

WATCHDOG_TIMEOUT_SEC = 0.250
HEARTBEAT_INTERVAL_MS = 80

_curr_dir = os.path.dirname(os.path.abspath(__file__))
_parent_dir = os.path.dirname(_curr_dir)

# Автоопределение корня: если есть /home/ftc/eternity, используем его, иначе текущую папку проекта
if os.path.exists('/home/ftc/eternity/programs'):
    DEPLOY_ROOT = '/home/ftc/eternity'
elif os.path.exists(os.path.join(_parent_dir, 'programs')):
    DEPLOY_ROOT = _parent_dir
else:
    DEPLOY_ROOT = os.environ.get('ETERNITY_ROOT', '/home/ftc/eternity')

PROGRAMS_DIR = os.path.join(DEPLOY_ROOT, 'programs')
LIB_DIR = os.path.join(DEPLOY_ROOT, 'lib')

CALIBRATIONS_FILE = os.path.join(LIB_DIR, 'gamepad_calibrations.json')
MATCH_LOG_FILE = os.path.join(DEPLOY_ROOT, 'match_latest.log')

START_FLAG_FILE = '/tmp/ftc_match_started' if os.name != 'nt' else os.path.join(os.environ.get('TEMP', '.'), 'ftc_match_started')
