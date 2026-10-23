#!/bin/bash
set -e

ROBOT_USER="ftc"
REMOTE_ROOT="/home/ftc/eternity"

echo "=========================================================="
echo " ⚙️ Настройка автозапуска Eternity Control Hub (systemd) "
echo "=========================================================="

# Остановка старой службы, если была
sudo systemctl stop eternity.service 2>/dev/null || true

# Создание systemd unit файла
sudo tee /etc/systemd/system/eternity.service > /dev/null << 'EOF'
[Unit]
Description=Eternity Control Hub 2.0 Server
After=network.target network-online.target
Wants=network.target

[Service]
Type=simple
User=ftc
WorkingDirectory=/home/ftc/eternity
ExecStart=/usr/bin/python3 /home/ftc/eternity/hub/chn.py
Restart=always
RestartSec=2
StandardOutput=append:/home/ftc/eternity/hub.log
StandardError=append:/home/ftc/eternity/hub.log
Environment=PYTHONUNBUFFERED=1
Environment=PYTHONIOENCODING=utf-8

[Install]
WantedBy=multi-user.target
EOF

# Перезагрузка демонов systemd и включение автозапуска
sudo systemctl daemon-reload
sudo systemctl enable eternity.service
sudo systemctl restart eternity.service

echo ""
echo "✅ Служба eternity.service успешно установлена и включена!"
echo "   Теперь при каждом включении питания робота Control Hub стартует САМ!"
echo ""
sudo systemctl status eternity.service --no-pager || true
