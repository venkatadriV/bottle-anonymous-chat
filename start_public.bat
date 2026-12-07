@echo off
cd /d "%~dp0"
echo Starting BottleChat with Public Mobile-Data HTTPS Tunnel...
".venv\Scripts\python.exe" launch_public.py
pause
