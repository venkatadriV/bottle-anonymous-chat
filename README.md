# BottleChat — Anonymous Men & Women Bottle QR Chat

A WhatsApp-style, mobile-first anonymous chat web app designed for two physical bottles:
- **Men Bottle QR** (`/scan/men`)
- **Women Bottle QR** (`/scan/women`)

When scanned, phones open a WhatsApp-style chat interface directly in the mobile browser with **zero sign-up, zero identity exposed, zero images/media, and zero external links**.

## Key Privacy & Safety Guarantees
1. **Zero Identity**: No login, phone number, email, avatar, or chat history storage. Sessions exist strictly in RAM and wipe immediately on disconnect or `Next`.
2. **No Images or Files**: No camera/gallery/upload buttons, clipboard image paste & file drag-and-drop are blocked in the browser, and binary WebSocket frames are rejected on the server.
3. **No Image URLs or Tracking Links**: Messages containing `http://`, `https://`, `www.`, `data:image/`, HTML tags, or media extensions (`.png`, `.jpg`, `.mp4`, etc.) are rejected server-side so nobody can send images or IP-grabber links.
4. **Safety Controls**: Includes rate limiting, **Clear**, **Next** (switch match & wipe chat), and **Report** (blocks re-matching with that session).

## Quick Start (Windows)
1. Double-click `start_server.bat`, or run in PowerShell:
   ```powershell
   cd D:\Bottle-Anonymous-Chat
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
2. Open **QR Print Studio** in your browser: `http://127.0.0.1:8000/qr`
3. Ready-to-print QR codes are also saved in `D:\Bottle-Anonymous-Chat\qr_codes\`:
   - `men_bottle_qr.png` & `men_bottle_sticker.png`
   - `women_bottle_qr.png` & `women_bottle_sticker.png`

## Regenerating QR Codes for a Public Domain
Once deployed (e.g., Render, Railway, Fly.io, or ngrok), regenerate the printable bottle stickers with your HTTPS URL:
```powershell
.\.venv\Scripts\python.exe generate_qrs.py --base-url https://your-domain.com
```
To lock two specific physical bottles to each other privately, pass `--pair`:
```powershell
.\.venv\Scripts\python.exe generate_qrs.py --base-url https://your-domain.com --pair BOTTLE01
```

## Running Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
