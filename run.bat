@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Network Checker 3D
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment...
  py -3 -m venv .venv || python -m venv .venv
)
call .venv\Scripts\activate.bat
if /I "%~1"=="--stop" goto :stop

echo ========================================
echo  NETWORK CHECKER 3D
echo ========================================
set "NETWORK_CHECKER_PID="
for /f %%P in ('python server_control.py pid') do set "NETWORK_CHECKER_PID=%%P"
if defined NETWORK_CHECKER_PID (
  echo A Network Checker server is already running. PID: %NETWORK_CHECKER_PID%
  choice /C OS /N /M "[O]pen dashboard or [S]top that server"
  if errorlevel 2 goto :stop
  start "" http://127.0.0.1:5000
  echo Dashboard opened. This window will remain open.
  pause
  exit /b 0
)
echo Checking dependencies...
python -m pip install --disable-pip-version-check -q -r requirements.txt
echo.
echo Starting one local controller at http://127.0.0.1:5000
echo Press Ctrl+C to stop it.
start "" http://127.0.0.1:5000
python app.py
echo.
echo Server stopped. Press any key to close.
pause >nul
exit /b 0

:stop
python server_control.py stop
echo Press any key to close.
pause >nul
exit /b 0
