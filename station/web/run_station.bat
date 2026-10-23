@echo off
chcp 65001 > nul
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel% equ 0 (
    set "PY_CMD=py -3"
) else (
    set "PY_CMD=python"
)

%PY_CMD% server.py
pause
