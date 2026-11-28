@echo off
REM Traffic Light Playground: live SUMO + web app + phone driving.
cd /d "%~dp0"
set PY=
where python >nul 2>nul && set PY=python
if "%PY%"=="" where py >nul 2>nul && set PY=py
if "%PY%"=="" (
  echo Python is not installed. Get it from https://www.python.org/downloads/  and tick "Add python.exe to PATH".
  pause & exit /b
)
%PY% -c "import traci, sumo" 2>nul || (
  echo Installing SUMO for Python - one time, about 1 minute...
  %PY% -m pip install eclipse-sumo traci
)
echo Starting... the page opens in 5 seconds. KEEP THIS WINDOW OPEN.
start "" cmd /c "timeout /t 5 >nul & start http://localhost:8000"
%PY% server.py
echo.
echo The server stopped. Scroll up to see why, or send a screenshot of this window.
pause
