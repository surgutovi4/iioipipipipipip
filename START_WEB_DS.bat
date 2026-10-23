@echo off
chcp 65001 > nul
echo ========================================================
echo    ⚡ ETERNITY DRIVER STATION 2.0 — MODERN WEB EDITION
echo ========================================================
echo.

REM Проверка наличия Python / py launcher
where py >nul 2>nul
if %errorlevel% equ 0 (
    set "PY_CMD=py -3"
) else (
    where python >nul 2>nul
    if %errorlevel% equ 0 (
        set "PY_CMD=python"
    ) else (
        echo ❌ Python не найден! Установите Python 3 с официального сайта python.org.
        pause
        exit /b 1
    )
)

echo Запуск веб-сервера Driver Station и открытие браузера...
echo.
%PY_CMD% "%~dp0station\web\server.py"

pause
