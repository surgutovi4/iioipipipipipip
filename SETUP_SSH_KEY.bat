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
echo    🔑 Настройка беспарольного SSH-доступа к Raspberry Pi
echo ======================================================================
echo  Этот скрипт один раз скопирует ваш ключ на робота.
echo  После этого пароль вводить БОЛЬШЕ НИКОГДА НЕ ПРИДЕТСЯ!
echo ======================================================================
echo.

set "KEY_FILE=%USERPROFILE%\.ssh\id_ed25519"
if not exist "%KEY_FILE%.pub" (
    echo [1/3] 🔑 Генерация локального SSH-ключа...
    if not exist "%USERPROFILE%\.ssh" mkdir "%USERPROFILE%\.ssh"
    ssh-keygen -t ed25519 -N "" -f "%KEY_FILE%"
) else (
    echo [1/3] 🔑 Локальный SSH-ключ уже существует.
)

echo [2/3] 📤 Копирование ключа на робота (%ROBOT_USER%@%ROBOT_IP%)...
echo ⚠️ Сейчас один (последний) раз потребуется ввести пароль от робота:
type "%KEY_FILE%.pub" | ssh -o StrictHostKeyChecking=accept-new %ROBOT_USER%@%ROBOT_IP% "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"

if errorlevel 1 (
    echo.
    echo ❌ Ошибка копирования ключа! Проверьте правильность введенного пароля и IP.
    pause
    exit /b 1
)

echo.
echo [3/3] 🧪 Тест беспарольного входа...
ssh -o BatchMode=yes -o ConnectTimeout=4 %ROBOT_USER%@%ROBOT_IP% "echo '✅ Беспарольный доступ работает идеально!'"

if errorlevel 1 (
    echo ⚠️ Не удалось зайти без пароля. Возможно, на роботе отключена авторизация по ключам в sshd_config.
) else (
    echo.
    echo ======================================================================
    echo  🎉 ГОТОВО! Теперь Driver Station и Deploy работают БЕЗ ПАРОЛЯ!
    echo ======================================================================
)

echo.
pause
