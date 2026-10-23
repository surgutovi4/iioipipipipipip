@echo off
chcp 65001 > nul

set "DEFAULT_IP=10.42.0.1"
set "ROBOT_USER=ftc"

if exist "%~dp0station\network_conf.json" (
    for /f "tokens=2 delims=:, " %%a in ('findstr "robot_ip" "%~dp0station\network_conf.json" 2^>nul') do (
        set "DEFAULT_IP=%%~a"
    )
)

set "ROBOT_IP=%~1"
if "%ROBOT_IP%"=="" (
    set "INPUT_IP="
    set /p "INPUT_IP=📡 Введите IP робота [%DEFAULT_IP%]: "
)
if not "%INPUT_IP%"=="" (
    for /f "tokens=* delims= " %%i in ("%INPUT_IP%") do set "INPUT_IP=%%i"
    set "ROBOT_IP=%INPUT_IP%"
)
if "%ROBOT_IP%"=="" set "ROBOT_IP=%DEFAULT_IP%"
if "%ROBOT_IP%"==" " set "ROBOT_IP=%DEFAULT_IP%"

echo ======================================================================
echo    🔍 Диагностика демонов и портов на роботе (%ROBOT_USER%@%ROBOT_IP%)
echo ======================================================================
echo.

ssh -o StrictHostKeyChecking=accept-new %ROBOT_USER%@%ROBOT_IP% "bash -s" << 'EOF'
echo "------------------------------------------------------------"
echo "1. 🔌 КТО ЗАНЯЛ ПОРТ 65432 (TCP) ПРЯМО СЕЙЧАС:"
echo "------------------------------------------------------------"
sudo ss -tulpn | grep 65432 || sudo lsof -i :65432 || sudo fuser 65432/tcp 2>/dev/null || echo "-> Порт 65432 СВОБОДЕН!"

echo ""
echo "------------------------------------------------------------"
echo "2. 🐍 ВСЕ ЗАПУЩЕННЫЕ ПРОЦЕССЫ PYTHON НА РОБОТЕ:"
echo "------------------------------------------------------------"
ps aux | grep -E "python3|python" | grep -v grep || echo "-> Нет запущенных python-процессов."

echo ""
echo "------------------------------------------------------------"
echo "3. ⚙️ ПОЛЬЗОВАТЕЛЬСКИЕ СЛУЖБЫ SYSTEMD (/etc/systemd/system):"
echo "------------------------------------------------------------"
ls -la /etc/systemd/system/*.service 2>/dev/null || echo "-> Служб не найдено."

echo ""
echo "------------------------------------------------------------"
echo "4. 🕒 АВТОЗАГРУЗКА В RC.LOCAL И CRON:"
echo "------------------------------------------------------------"
if [ -f /etc/rc.local ]; then
    echo "--- /etc/rc.local ---"
    grep -v "^#" /etc/rc.local | grep -v "^$" || echo "rc.local пуст"
fi
crontab -l 2>/dev/null && echo "--- Crontab пользователя ftc активен ---" || true
sudo crontab -l 2>/dev/null && echo "--- Root crontab активен ---" || true
echo "------------------------------------------------------------"
EOF

echo.
echo ======================================================================
echo Хотите принудительно убить процесс, занимающий порт 65432?
echo ======================================================================
set /p "KILL_CONFIRM=Освободить порт 65432? (Y/N) [Y]: "
if "%KILL_CONFIRM%"=="" set "KILL_CONFIRM=Y"
if /i "%KILL_CONFIRM%"=="Y" (
    echo.
    echo 🛑 Освобождение порта 65432...
    ssh %ROBOT_USER%@%ROBOT_IP% "sudo fuser -k -9 65432/tcp 2>/dev/null; fuser -k -9 65432/tcp 2>/dev/null; pkill -9 -f chn.py 2>/dev/null; echo '✅ Порт 65432 очищен!'"
)

echo.
pause
