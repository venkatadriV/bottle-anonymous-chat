"""QR code and printable bottle sticker generator."""

from __future__ import annotations

import io
import socket
from pathlib import Path
from typing import Literal

import qrcode
from PIL import Image, ImageDraw, ImageFont
from qrcode.constants import ERROR_CORRECT_H

BottleRole = Literal["men", "women"]


def detect_local_ip() -> str:
    """Best-effort detection of the host machine's LAN IP for local phone scanning."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


def build_scan_url(base_url: str, role: BottleRole, pair_code: str | None = None) -> str:
    clean_base = base_url.strip().rstrip("/")
    url = f"{clean_base}/scan/{role}"
    if pair_code:
        url = f"{url}?pair={pair_code}"
    return url


def generate_qr_png(url: str, fill_color: str = "#111b21", back_color: str = "#ffffff") -> bytes:
    """Return high-error-correction PNG bytes suitable for curved bottle labels."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_H,
        box_size=12,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color=fill_color, back_color=back_color).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def generate_bottle_card_png(
    url: str,
    role: BottleRole,
    pair_code: str | None = None,
) -> bytes:
    """Generate a high-contrast printable sticker card for Men or Women bottle."""
    width, height = 720, 960
    if role == "men":
        accent = "#0f766e"
        header_bg = "#0b141a"
        badge_bg = "#134e4a"
        title = "MEN BOTTLE"
        subtitle = "Scan to Chat with a Women Bottle"
        qr_fg = "#0b141a"
    else:
        accent = "#00a884"
        header_bg = "#111b21"
        badge_bg = "#065f46"
        title = "WOMEN BOTTLE"
        subtitle = "Scan to Chat with a Men Bottle"
        qr_fg = "#064e3b"

    card = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(card)

    # Outer border
    draw.rounded_rectangle(
        [(16, 16), (width - 16, height - 16)],
        radius=36,
        outline=accent,
        width=8,
        fill="#f8fafc",
    )

    # Top header banner
    draw.rounded_rectangle(
        [(28, 28), (width - 28, 210)],
        radius=28,
        fill=header_bg,
    )

    font_title = _load_font(48, bold=True)
    font_sub = _load_font(25, bold=False)
    font_badge = _load_font(22, bold=True)
    font_footer = _load_font(20, bold=False)

    draw.text((width // 2, 92), title, fill="#ffffff", font=font_title, anchor="mm")
    draw.text((width // 2, 154), subtitle, fill="#d1fae5", font=font_sub, anchor="mm")

    # QR code centered
    qr_bytes = generate_qr_png(url, fill_color=qr_fg, back_color="#ffffff")
    qr_img = Image.open(io.BytesIO(qr_bytes)).convert("RGB")
    qr_size = 470
    qr_img = qr_img.resize((qr_size, qr_size), Image.Resampling.NEAREST)
    qr_x = (width - qr_size) // 2
    qr_y = 248

    draw.rounded_rectangle(
        [(qr_x - 20, qr_y - 20), (qr_x + qr_size + 20, qr_y + qr_size + 20)],
        radius=24,
        fill="#ffffff",
        outline="#cbd5e1",
        width=3,
    )
    card.paste(qr_img, (qr_x, qr_y))

    # Safety pill
    pill_y1, pill_y2 = 768, 826
    draw.rounded_rectangle(
        [(64, pill_y1), (width - 64, pill_y2)],
        radius=28,
        fill=badge_bg,
    )
    draw.text(
        (width // 2, (pill_y1 + pill_y2) // 2),
        "100% ANONYMOUS  •  TEXT ONLY  •  NO IMAGES",
        fill="#ecfdf5",
        font=font_badge,
        anchor="mm",
    )

    footer_line = f"Pair Code: {pair_code}" if pair_code else "Open camera & scan • No login required"
    draw.text((width // 2, 868), footer_line, fill="#334155", font=font_footer, anchor="mm")
    draw.text((width // 2, 904), url, fill="#64748b", font=_load_font(17), anchor="mm")

    out = io.BytesIO()
    card.save(out, format="PNG")
    return out.getvalue()
