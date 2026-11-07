@echo off
chcp 65001 > nul

set "SCRIPT_DIR=%~dp0"
set "ROBOT_USER=ftc"
set "REMOTE_ROOT=/home/ftc/eternity"
set "DEFAULT_IP=10.42.0.1"

echo ======================================================================
echo    🚀 Eternity Control Hub 2.0 — Быстрый Деплой на Raspberry Pi
echo ======================================================================
echo.

REM 1. Определение сохраненного IP из network_conf.json
if exist "%SCRIPT_DIR%station\network_conf.json" (
    for /f "tokens=2 delims=:, " %%a in ('findstr "robot_ip" "%SCRIPT_DIR%station\network_conf.json" 2^>nul') do (
        set "DEFAULT_IP=%%~a"
    )
)

REM 2. Ввод IP адреса малинки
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

REM 3. Сохранение IP в station\network_conf.json
(
echo {
echo   "robot_ip": "%ROBOT_IP%",
echo   "port": 65432
echo }
) > "%SCRIPT_DIR%station\network_conf.json"

set "SSH_OPTS=-o ConnectTimeout=6 -o StrictHostKeyChecking=accept-new"

echo.
echo ----------------------------------------------------------------------
echo  Параметры деплоя:
echo    • Робот:  %ROBOT_USER%@%ROBOT_IP%
echo    • Папка:  %REMOTE_ROOT%
echo ----------------------------------------------------------------------
echo.

REM 4. Очистка старых процессов и подготовка директорий (в один SSH вызов)
echo [1/2] 🛑 Очистка процессов и подготовка папок на роботе...
ssh %SSH_OPTS% %ROBOT_USER%@%ROBOT_IP% "pkill -9 -f 'python3' 2>/dev/null; pkill -9 -f 'python' 2>/dev/null; fuser -k -9 65432/tcp 2>/dev/null; fuser -k -9 /dev/ttyUSB* 2>/dev/null; fuser -k -9 /dev/ttyACM* 2>/dev/null; fuser -k -9 /dev/spidev* 2>/dev/null; rm -f /tmp/ftc_match_started; mkdir -p %REMOTE_ROOT%/hub %REMOTE_ROOT%/programs %REMOTE_ROOT%/lib %REMOTE_ROOT%/pinpoint; exit 0"
if errorlevel 1 goto :ssh_error

REM 5. Копирование файлов (в один вызов)
echo [2/2] 📤 Копирование файлов (hub, lib, programs)...
where rsync >nul 2>nul
if %errorlevel% equ 0 (
    rsync -avz "%SCRIPT_DIR%hub/" "%ROBOT_USER%@%ROBOT_IP%:%REMOTE_ROOT%/hub/"
    rsync -avz "%SCRIPT_DIR%lib/" "%ROBOT_USER%@%ROBOT_IP%:%REMOTE_ROOT%/lib/"
    rsync -avz "%SCRIPT_DIR%programs/" "%ROBOT_USER%@%ROBOT_IP%:%REMOTE_ROOT%/programs/"
    rsync -avz "%SCRIPT_DIR%pinpoint/" "%ROBOT_USER%@%ROBOT_IP%:%REMOTE_ROOT%/pinpoint/"
) else (
    scp -r %SSH_OPTS% "%SCRIPT_DIR%hub" "%SCRIPT_DIR%lib" "%SCRIPT_DIR%programs" "%SCRIPT_DIR%pinpoint" "%ROBOT_USER%@%ROBOT_IP%:%REMOTE_ROOT%/"
)
if errorlevel 1 goto :copy_error

echo.
echo ======================================================================
echo  ✅ ДЕПЛОЙ УСПЕШНО ЗАВЕРШЁН!
echo ======================================================================
echo    • Файлы обновлены в %REMOTE_ROOT%
echo    • Никакие демоны и автостарты НЕ запущены (система чиста).
echo.
echo  🧪 Для прямого тестирования программы (без сервера):
echo     ssh %ROBOT_USER%@%ROBOT_IP% "python3 %REMOTE_ROOT%/programs/teleop_mecanum.py"
echo.
echo  🎮 Для запуска сервера Control Hub вручную:
echo     ssh %ROBOT_USER%@%ROBOT_IP% "python3 %REMOTE_ROOT%/hub/chn.py"
echo ======================================================================
goto :end

:ssh_error
echo.
echo ❌ Ошибка подключения по SSH к %ROBOT_USER%@%ROBOT_IP%!
echo    Проверьте:
echo    1. Включена ли Raspberry Pi и подключена ли к Wi-Fi сети?
echo    2. Правильный ли IP адрес (%ROBOT_IP%)?
echo    3. Доступен ли пользователь %ROBOT_USER%?
goto :end

:copy_error
echo.
echo ❌ Ошибка копирования файлов на малинку!
goto :end

:end
echo.
pause