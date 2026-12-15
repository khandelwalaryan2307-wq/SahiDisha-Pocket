@echo off
setlocal
cd /d "%~dp0"
title SahiDisha - PUBLIC LINK - keep open
echo.
echo  SahiDisha - public link for judges
echo  ----------------------------------
echo  This gives your running SahiDisha a temporary public https address
echo  (Cloudflare's free "quick tunnel", no account needed).
echo.
echo  IMPORTANT:
echo   - Start-SahiDisha.bat must already be running.
echo   - Anyone who has the link can use the site (upload, view, delete),
echo     so share it only with the judges, and close this window afterwards.
echo   - The link stops working when you close this window or the laptop sleeps.
echo.
if not exist "cloudflared.exe" (
  echo  [..] Downloading cloudflared.exe from Cloudflare's official GitHub release
  powershell -NoProfile -Command "Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile 'cloudflared.exe'"
  if not exist "cloudflared.exe" (
    echo  [X] Download failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
)
echo  [..] Opening the tunnel. Look below for a line like:
echo        https://something-random.trycloudflare.com
echo      That is your public link. Open it on your phone to test it.
echo.
cloudflared.exe tunnel --url http://localhost:3000
pause
