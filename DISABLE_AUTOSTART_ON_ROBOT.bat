@echo off
chcp 65001 > nul

set "SCRIPT_DIR=%~dp0"
set "ROBOT_USER=ftc"
set "REMOTE_ROOT=/home/ftc/eternity"
set "DEFAULT_IP=10.42.0.1"

echo ======================================================================
echo    🛑 Отключение автозапуска и демонов на Raspberry Pi
echo ======================================================================
echo.

if exist "%SCRIPT_DIR%station\network_conf.json" (
    for /f "tokens=2 delims=:, " %%a in ('findstr "robot_ip" "%SCRIPT_DIR%station\network_conf.json" 2^>nul') do (
        set "DEFAULT_IP=%%~a"
    )
)

set "ROBOT_IP=%~1"
if "%ROBOT_IP%"=="" (
    set "INPUT_IP="
    set /p "INPUT_IP=📡 Введите IP Raspberry Pi [%DEFAULT_IP%]: "
)
if not "%INPUT_IP%"=="" (
    for /f "tokens=* delims= " %%i in ("%INPUT_IP%") do set "INPUT_IP=%%i"
    set "ROBOT_IP=%INPUT_IP%"
)
if "%ROBOT_IP%"=="" set "ROBOT_IP=%DEFAULT_IP%"
if "%ROBOT_IP%"==" " set "ROBOT_IP=%DEFAULT_IP%"

set "SSH_OPTS=-o ConnectTimeout=6 -o StrictHostKeyChecking=accept-new"

echo.
echo 🛑 Остановка и отключение службы eternity.service на Raspberry Pi (%ROBOT_IP%)...
ssh %SSH_OPTS% %ROBOT_USER%@%ROBOT_IP% "sudo systemctl stop eternity.service 2>/dev/null; sudo systemctl disable eternity.service 2>/dev/null; pkill -9 -f 'python3' 2>/dev/null; pkill -9 -f 'python' 2>/dev/null; fuser -k -9 65432/tcp 2>/dev/null; fuser -k -9 /dev/ttyUSB* 2>/dev/null; fuser -k -9 /dev/ttyACM* 2>/dev/null; fuser -k -9 /dev/spidev* 2>/dev/null; rm -f /tmp/ftc_match_started; exit 0"
if errorlevel 1 goto :err

echo.
echo ======================================================================
echo  ✅ АВТОЗАПУСК И ДЕМОНЫ ПОЛНОСТЬЮ ОТКЛЮЧЕНЫ!
echo ======================================================================
echo  • Служба eternity.service отключена (малинка чистая при старте).
echo  • Все фоновые процессы завершены, порты и SPI свободны.
echo.
echo  🧪 Теперь вы можете напрямую тестировать программы через SSH:
echo     ssh %ROBOT_USER%@%ROBOT_IP% "python3 %REMOTE_ROOT%/programs/teleop_mecanum.py"
echo ======================================================================
goto :end

:err
echo.
echo ❌ Ошибка подключения к роботу по SSH!
echo Проверьте подключение к Wi-Fi и IP адрес (%ROBOT_IP%).

:end
echo.
pause
