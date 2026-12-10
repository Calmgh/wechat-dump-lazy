@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo.
echo  ==================================================
echo   WeChat one-step dump  ^|  local only, no upload
echo  ==================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo  [x] Python not found in PATH.
    echo      Install Python 3.10+ from https://www.python.org/downloads/
    echo      and tick "Add python.exe to PATH" during setup.
    echo.
    pause
    exit /b 1
)

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
    echo  [x] Python 3.10 or newer is required.
    python --version
    echo.
    pause
    exit /b 1
)

python "%~dp0src\onestep.py" %*

set RC=%ERRORLEVEL%
echo.
if not "%RC%"=="0" (
    echo  [!] exited with code %RC%
) else (
    echo  [ok] finished
)
echo.
pause
exit /b %RC%
