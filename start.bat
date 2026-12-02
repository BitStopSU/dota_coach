@echo off
setlocal
cd /d "%~dp0"

title Dota Coach

rem ── 1. Ищем Python ──
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"

if not defined PY (
    echo.
    echo Python не найден.
    echo Установи Python 3.10+ с https://www.python.org/downloads/
    echo и обязательно поставь галочку "Add Python to PATH".
    echo.
    start "" "https://www.python.org/downloads/"
    pause
    exit /b 1
)

rem ── 2. Виртуальное окружение ──
if not exist ".venv\Scripts\python.exe" (
    echo Первый запуск: создаю окружение...
    %PY% -m venv .venv
    if errorlevel 1 goto :error
)

set "VENV_PY=.venv\Scripts\python.exe"
set "VENV_PYW=.venv\Scripts\pythonw.exe"

rem ── 3. Зависимости ──
"%VENV_PY%" -c "import flask, requests, PyQt5, pyttsx3, openai" >nul 2>nul
if errorlevel 1 (
    echo Устанавливаю зависимости, это может занять пару минут...
    "%VENV_PY%" -m pip install --upgrade pip >nul 2>nul
    "%VENV_PY%" -m pip install -r requirements.txt
    if errorlevel 1 goto :error
)

rem ── 4. Запуск без консоли ──
start "" "%VENV_PYW%" run.py
exit /b 0

:error
echo.
echo Не удалось подготовить зависимости.
echo Открой командную строку в этой папке и выполни:
echo     python -m pip install -r requirements.txt
echo.
pause
exit /b 1
