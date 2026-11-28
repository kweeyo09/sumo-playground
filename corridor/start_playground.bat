@echo off
REM Traffic Light Playground: live SUMO + web app + phone driving.
REM First time only:  pip install eclipse-sumo traci
cd /d "%~dp0"
start "" http://localhost:8000
python server.py
pause
