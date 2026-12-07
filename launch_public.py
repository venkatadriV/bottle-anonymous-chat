"""Launch BottleChat + Cloudflare Quick Tunnel and auto-generate mobile-data QR codes."""

from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

from app.qr_generator import build_scan_url, generate_bottle_card_png, generate_qr_png

BASE_DIR = Path(__file__).resolve().parent
CLOUDFLARED = BASE_DIR / "bin" / "cloudflared.exe"
OUT_DIR = BASE_DIR / "qr_codes"
TRYCF_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def main() -> None:
    if not CLOUDFLARED.exists():
        print(f"ERROR: {CLOUDFLARED} not found.")
        sys.exit(1)

    server_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(BASE_DIR),
    )
    time.sleep(1.5)

    tunnel_proc = subprocess.Popen(
        [str(CLOUDFLARED), "tunnel", "--url", "http://127.0.0.1:8000"],
        cwd=str(BASE_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    public_url: str | None = None
    try:
        assert tunnel_proc.stdout is not None
        for line in tunnel_proc.stdout:
            print(line, end="")
            if public_url is None:
                match = TRYCF_PATTERN.search(line)
                if match:
                    public_url = match.group(0)
                    OUT_DIR.mkdir(parents=True, exist_ok=True)
                    for role in ("men", "women"):
                        url = build_scan_url(public_url, role)
                        (OUT_DIR / f"{role}_bottle_qr.png").write_bytes(generate_qr_png(url))
                        (OUT_DIR / f"{role}_bottle_sticker.png").write_bytes(
                            generate_bottle_card_png(url, role)
                        )
                    print("\n========================================================")
                    print(f"  PUBLIC MOBILE-DATA URL: {public_url}")
                    print(f"  MEN QR:   {public_url}/scan/men")
                    print(f"  WOMEN QR: {public_url}/scan/women")
                    print(f"  Updated QR PNGs in: {OUT_DIR}")
                    print("========================================================\n")
    except KeyboardInterrupt:
        pass
    finally:
        tunnel_proc.terminate()
        server_proc.terminate()


if __name__ == "__main__":
    main()
