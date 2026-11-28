@echo off
REM Live sensor demo in SUMO's own GUI, driven by the TraCI smart-crossing controller.
REM Usage: live_demo.bat S2_smart   (or B0_today, S1_fixed, S3_table, S4_smart_table, S6_stagger ...)
cd /d "%~dp0"
set SUMO_BIN=sumo-gui
set SIMEND=3900
if "%1"=="" (python run_scenario.py S2_smart 1) else (python run_scenario.py %1 1)
