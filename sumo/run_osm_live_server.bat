@echo off
setlocal
set "PROJECT_ROOT=%~dp0.."
if not defined PYTHON_EXE set "PYTHON_EXE=C:\Users\angel\AppData\Local\Python\pythoncore-3.14-64\python.exe"
if not exist "%PYTHON_EXE%" (
  echo Python not found: "%PYTHON_EXE%"
  echo Set PYTHON_EXE to your Python executable and run this file again.
  exit /b 1
)
pushd "%PROJECT_ROOT%"
"%PYTHON_EXE%" "%~dp0osm_live_server.py" %*
set "EXIT_CODE=%ERRORLEVEL%"
popd
exit /b %EXIT_CODE%
