#!/bin/bash
set -e

ROBOT_USER="ftc"
REMOTE_ROOT="/home/ftc/eternity"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CONF_FILE="${SCRIPT_DIR}/station/network_conf.json"

DEFAULT_IP="10.42.0.1"

if [ -f "$CONF_FILE" ]; then
    EXTRACTED_IP=$(grep -o '"robot_ip"[[:space:]]*:[[:space:]]*"[^"]*"' "$CONF_FILE" | head -n1 | cut -d'"' -f4 || true)
    if [ -n "$EXTRACTED_IP" ]; then
        DEFAULT_IP="$EXTRACTED_IP"
    fi
fi

ROBOT_IP="${1:-}"
if [ -z "$ROBOT_IP" ]; then
    read -p "📡 Введите IP Raspberry Pi [${DEFAULT_IP}]: " INPUT_IP
    ROBOT_IP="${INPUT_IP:-$DEFAULT_IP}"
fi

echo ""
echo "======================================================================"
echo "   🚀 Деплой на ${ROBOT_USER}@${ROBOT_IP}:${REMOTE_ROOT}"
echo "======================================================================"
echo ""

# Сохранение IP в network_conf.json для синхронизации
cat <<EOF > "$CONF_FILE"
{
  "robot_ip": "${ROBOT_IP}",
  "port": 65432
}
EOF

SSH_OPTS="-o ConnectTimeout=6 -o StrictHostKeyChecking=accept-new"

echo "[1/2] 🛑 Очистка процессов и подготовка структуры директорий..."
ssh $SSH_OPTS "${ROBOT_USER}@${ROBOT_IP}" "pkill -9 -f 'python3' 2>/dev/null; pkill -9 -f 'python' 2>/dev/null; fuser -k -9 65432/tcp 2>/dev/null; fuser -k -9 /dev/ttyUSB* 2>/dev/null; fuser -k -9 /dev/ttyACM* 2>/dev/null; fuser -k -9 /dev/spidev* 2>/dev/null; rm -f /tmp/ftc_match_started; mkdir -p ${REMOTE_ROOT}/{hub,programs,lib,pinpoint}; exit 0"

echo "[2/2] 📤 Копирование файлов..."
rsync -avz --progress "${SCRIPT_DIR}/hub/" "${ROBOT_USER}@${ROBOT_IP}:${REMOTE_ROOT}/hub/"
rsync -avz --progress "${SCRIPT_DIR}/lib/" "${ROBOT_USER}@${ROBOT_IP}:${REMOTE_ROOT}/lib/"
rsync -avz --progress "${SCRIPT_DIR}/programs/" "${ROBOT_USER}@${ROBOT_IP}:${REMOTE_ROOT}/programs/"
rsync -avz --progress "${SCRIPT_DIR}/pinpoint/" "${ROBOT_USER}@${ROBOT_IP}:${REMOTE_ROOT}/pinpoint/"

echo ""
echo "======================================================================"
echo " ✅ ДЕПЛОЙ УСПЕШНО ЗАВЕРШЁН!"
echo "======================================================================"
echo "   • Файлы обновлены в ${REMOTE_ROOT}"
echo "   • Никакие демоны и автостарты НЕ запущены (система чиста)."
echo ""
echo "   🧪 Для прямого тестирования программы (без сервера):"
echo "      ssh ${ROBOT_USER}@${ROBOT_IP} 'python3 ${REMOTE_ROOT}/programs/teleop_mecanum.py'"
echo ""
echo "   🎮 Для запуска сервера Control Hub вручную:"
echo "      ssh ${ROBOT_USER}@${ROBOT_IP} 'python3 ${REMOTE_ROOT}/hub/chn.py'"
echo "======================================================================"
