@echo off
REM Traffic Light Playground: live SUMO + web app + phone driving.
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  where py >nul 2>nul && (set PY=py) || (echo Python is not installed. Get it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) & pause & exit /b)
) else (set PY=python)
%PY% -c "import traci, sumo" 2>nul || (
  echo Installing SUMO for Python - one time, about 1 minute...
  %PY% -m pip install eclipse-sumo traci
)
start "" http://localhost:8000
%PY% server.py
pause
