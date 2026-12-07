"""Generate ready-to-print Men and Women bottle QR codes and sticker cards."""

from __future__ import annotations

import argparse
from pathlib import Path

from app.qr_generator import (
    build_scan_url,
    detect_local_ip,
    generate_bottle_card_png,
    generate_qr_png,
)
from app.safety import sanitize_pair_code


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Men & Women bottle QR codes.")
    parser.add_argument(
        "--base-url",
        default=None,
        help="Public or LAN base URL (defaults to http://<your-lan-ip>:8000)",
    )
    parser.add_argument(
        "--pair",
        default=None,
        help="Optional pair code if two physical bottles should only connect to each other.",
    )
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parent / "qr_codes"),
        help="Output folder for PNG files.",
    )
    args = parser.parse_args()

    base_url = (args.base_url or f"http://{detect_local_ip()}:8000").rstrip("/")
    pair_code = sanitize_pair_code(args.pair)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for role in ("men", "women"):
        url = build_scan_url(base_url, role, pair_code)
        qr_path = out_dir / f"{role}_bottle_qr.png"
        card_path = out_dir / f"{role}_bottle_sticker.png"

        qr_path.write_bytes(generate_qr_png(url))
        card_path.write_bytes(generate_bottle_card_png(url, role, pair_code))
        print(f"[{role.upper()}] URL: {url}")
        print(f"  QR PNG:      {qr_path}")
        print(f"  Sticker PNG: {card_path}")


if __name__ == "__main__":
    main()
