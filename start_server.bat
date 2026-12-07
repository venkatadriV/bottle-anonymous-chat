@echo off
cd /d "%~dp0"
echo ============================================
echo   BottleChat - Anonymous QR Chat Server
echo ============================================
echo.
".venv\Scripts\python.exe" -c "from app.qr_generator import detect_local_ip; ip = detect_local_ip(); print(f'Local Browser: http://127.0.0.1:8000\nWi-Fi Phones:  http://{ip}:8000\nQR Studio:     http://127.0.0.1:8000/qr')"
echo.
echo Press Ctrl+C to stop the server.
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
