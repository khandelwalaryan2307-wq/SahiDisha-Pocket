@echo off
setlocal
cd /d "%~dp0"
title SahiDisha - setup and start
set "LOG=%~dp0SahiDisha_setup_log.txt"
echo ==== %date% %time% ==== > "%LOG%"

echo.
echo  SahiDisha - one-click setup and start
echo  -------------------------------------
echo  Details of every step are written to SahiDisha_setup_log.txt
echo.

python --version >> "%LOG%" 2>&1
if errorlevel 1 (
  echo  [X] Python was not found. Install Python 3.11 or 3.12 from https://www.python.org/downloads/
  echo      and tick "Add python.exe to PATH" during install, then run this file again.
  echo PYTHON MISSING >> "%LOG%"
  pause
  exit /b 1
)
node --version >> "%LOG%" 2>&1
if errorlevel 1 (
  echo  [X] Node.js was not found. Install the LTS version from https://nodejs.org/ then run this file again.
  echo NODE MISSING >> "%LOG%"
  pause
  exit /b 1
)
echo  [OK] Python and Node.js found
echo  [..] Stopping any SahiDisha servers that are already running
taskkill /F /T /FI "WINDOWTITLE eq SahiDisha BACKEND*" >nul 2>&1
taskkill /F /T /FI "WINDOWTITLE eq SahiDisha WEBSITE*" >nul 2>&1
rem Windows Terminal hides window titles, so also stop SahiDisha's own processes by command line
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.Name -ne 'powershell.exe' -and $_.CommandLine -and ($_.CommandLine -like '*uvicorn app.main*' -or $_.CommandLine -like '*sahidisha\frontend*next*') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >> "%LOG%" 2>&1
timeout /t 2 /nobreak >nul

if not exist "sahidisha\backend\app\main.py" (
  echo  [..] Unzipping the project
  powershell -NoProfile -Command "Expand-Archive -Force -Path 'SahiDisha.zip' -DestinationPath '.'" >> "%LOG%" 2>&1
  if errorlevel 1 goto :fail
)
echo  [OK] Project files ready in %~dp0sahidisha

cd /d "%~dp0sahidisha\backend"
if not exist ".installed" (
  echo  [..] Creating Python environment
  if not exist ".venv\Scripts\python.exe" python -m venv .venv >> "%LOG%" 2>&1
  if not exist ".venv\Scripts\python.exe" goto :fail
  echo  [..] Installing PyTorch CPU build - about 200 MB, takes a few minutes
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >> "%LOG%" 2>&1
  ".venv\Scripts\python.exe" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu >> "%LOG%" 2>&1
  if errorlevel 1 goto :fail
  echo  [..] Installing YOLO, FastAPI and the other backend packages
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt >> "%LOG%" 2>&1
  if errorlevel 1 goto :fail
  echo done> .installed
)
if not exist ".env" copy ".env.example" ".env" >nul
echo  [OK] Backend ready

cd /d "%~dp0sahidisha\frontend"
if not exist "node_modules\next" (
  echo  [..] Installing website packages - takes a few minutes
  call npm install >> "%LOG%" 2>&1
  if errorlevel 1 goto :fail
)
if not exist ".env.local" copy ".env.example" ".env.local" >nul
echo  [..] Building the website (fast production mode) - about a minute
call npm run build >> "%LOG%" 2>&1
if errorlevel 1 goto :fail
echo  [OK] Website ready

echo  [..] Starting the backend on http://localhost:8000
start "SahiDisha BACKEND - keep open" /D "%~dp0sahidisha\backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"
echo  [..] Starting the website on http://localhost:3000
start "SahiDisha WEBSITE - keep open" /D "%~dp0sahidisha\frontend" cmd /k "npm run start"

echo  [..] Waiting for the servers to start
timeout /t 12 /nobreak >nul
start "" "http://localhost:3000"
echo.
echo  [OK] SahiDisha is running:  http://localhost:3000
echo      Keep the two server windows open while you use it. Close them to stop.
echo      Next time, just double-click this file again (installs are skipped).
echo      To show judges on their own devices: double-click Share-Online.bat
echo ALL OK >> "%LOG%"
pause
exit /b 0

:fail
echo.
echo  [X] A step failed. The details are in SahiDisha_setup_log.txt
echo FAILED >> "%LOG%"
pause
exit /b 1
