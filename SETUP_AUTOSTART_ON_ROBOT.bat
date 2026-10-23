@echo off
chcp 65001 > nul

set "SCRIPT_DIR=%~dp0"
set "ROBOT_USER=ftc"
set "REMOTE_ROOT=/home/ftc/eternity"
set "DEFAULT_IP=10.42.0.1"

echo ======================================================================
echo    ⚙️ Установка Автозапуска Eternity Control Hub на Raspberry Pi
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
echo [1/2] 📤 Копирование скрипта автозапуска на робота (%ROBOT_IP%)...
scp %SSH_OPTS% "%SCRIPT_DIR%hub\setup_autostart.sh" %ROBOT_USER%@%ROBOT_IP%:%REMOTE_ROOT%/hub/setup_autostart.sh
if errorlevel 1 goto :err

echo [2/2] ⚙️ Активация службы systemd на Raspberry Pi...
ssh %SSH_OPTS% %ROBOT_USER%@%ROBOT_IP% "chmod +x %REMOTE_ROOT%/hub/setup_autostart.sh && bash %REMOTE_ROOT%/hub/setup_autostart.sh"
if errorlevel 1 goto :err

echo.
echo ======================================================================
echo  ✅ АВТОЗАПУСК УСПЕШНО НАСТРОЕН!
echo ======================================================================
echo  Теперь при включении робота Control Hub стартует автоматически.
echo  Вы можете просто подключиться к Wi-Fi и запустить START_QUICK_DS.bat!
echo ======================================================================
goto :end

:err
echo.
echo ❌ Ошибка подключения к роботу по SSH!
echo Проверьте:
echo 1. Подключен ли ПК к Wi-Fi сети робота?
echo 2. Правильный ли IP адрес (%ROBOT_IP%)?
echo 3. Отключен ли VPN на ноутбуке?

:end
echo.
pause
