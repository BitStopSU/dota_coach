@echo off
rem Сборка одного .exe (Windows 10/11). Запускать один раз на Windows-машине.
rem Готовый файл: dist\Dota Coach.exe — Python на целевой машине не нужен.
setlocal
cd /d "%~dp0"

where py >nul 2>nul && set "PY=py -3" || set "PY=python"

%PY% -m pip install --upgrade pyinstaller || goto :error
%PY% -m pip install -r requirements.txt || goto :error

%PY% -m PyInstaller ^
  --noconfirm --clean --onefile --noconsole ^
  --name "Dota Coach" ^
  --collect-all pyttsx3 ^
  --add-data "data;data" ^
  --add-data "images;images" ^
  --add-data "gamestate_integration_coach.cfg;." ^
  main.py || goto :error

echo.
echo Готово: dist\Dota Coach.exe
echo Этот файл можно переносить на другой компьютер — Python не нужен.
echo Для установщика запусти installer\build_installer.bat (нужен Inno Setup).
pause
exit /b 0

:error
echo.
echo Сборка не удалась.
pause
exit /b 1
