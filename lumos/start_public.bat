@echo off
rem Lumos live demo from this laptop, shared with a free Cloudflare quick tunnel (no Cloudflare account needed).
rem Needs: python with requirements.txt installed, and cloudflared:  winget install --id Cloudflare.cloudflared
rem Close this window (or press Ctrl+C) to stop sharing. The link changes every time.
cd /d "%~dp0"
where cloudflared >nul 2>nul || (
  echo cloudflared is not installed. Install it with:  winget install --id Cloudflare.cloudflared
  pause
  exit /b 1
)
echo Starting the Lumos server on http://localhost:8000 ...
start "Lumos server" /min python server.py
timeout /t 8 /nobreak >nul
echo.
echo Opening the tunnel. Your public link (https://....trycloudflare.com) appears below in a few seconds:
echo.
cloudflared tunnel --no-autoupdate --url http://localhost:8000 2>&1 | findstr /i "trycloudflare.com"
