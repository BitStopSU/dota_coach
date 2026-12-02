@echo off
rem Полная сборка установщика Windows 10/11:
rem   1) PyInstaller -> dist\Dota Coach.exe
rem   2) Inno Setup  -> dist_installer\DotaCoach-Setup-*.exe
rem
rem Требования: Python 3.10+ и Inno Setup 6 (https://jrsoftware.org/isinfo.php).
setlocal
cd /d "%~dp0"

echo === Шаг 1/2: сборка exe ===
pushd "%CD%"
call ..\build_exe.bat
if errorlevel 1 (
  popd
  goto :error
)
popd
if not exist "..\dist\Dota Coach.exe" (
  echo.
  echo Не найден ..\dist\Dota Coach.exe — сначала успешно собери exe.
  pause
  exit /b 1
)

echo.
echo === Шаг 2/2: сборка установщика ===
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
  echo.
  echo Inno Setup 6 не найден.
  echo Установи его с https://jrsoftware.org/isinfo.php и запусти этот файл снова.
  pause
  exit /b 1
)

"%ISCC%" DotaCoach.iss || goto :error

echo.
echo Готово: dist_installer\DotaCoach-Setup-*.exe
pause
exit /b 0

:error
echo.
echo Сборка установщика не удалась.
pause
exit /b 1
