@echo off
chcp 65001 > nul
echo ========================================================
echo    📹 Тест видеопотока веб-камеры для Driver Station
echo ========================================================
echo.

where py >nul 2>nul
if %errorlevel% equ 0 (
    set "PY_CMD=py -3"
) else (
    set "PY_CMD=python"
)

echo Запуск трансляции с локальной веб-камеры на http://localhost:8080/?action=stream...
echo.
%PY_CMD% "%~dp0hub\camera_stream.py"

pause
