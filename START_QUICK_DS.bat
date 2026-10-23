@echo off
chcp 65001 > nul
echo ========================================================
echo    🚀 Quick Driver Station (2 Мотора) — Eternity Hub
echo ========================================================
echo.

REM Проверка наличия Python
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

%PY_CMD% "%~dp0station\quick_ds.py"

pause
