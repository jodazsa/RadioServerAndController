@echo off
cd /d %~dp0

:: Start the Python server (keep window open so you can close it later)
start "PiMusicServer" python pi-music-server.py

:: Wait for server to start
timeout /t 2 /nobreak >nul

:: Start Chrome in app mode
start chrome.exe --app=file:///%~dp0pi-music-controller.html