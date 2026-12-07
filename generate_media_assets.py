"""Generate built-in vector stickers and multi-frame animated GIFs for BottleChat."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
STICKERS_DIR = BASE_DIR / "static" / "stickers"
GIFS_DIR = BASE_DIR / "static" / "gifs"


STICKER_SPECS: list[tuple[str, str, str, str, str]] = [
    ("wave", "Hey!", "#0f766e", "#99f6e4", "👋"),
    ("cheers", "Cheers!", "#065f46", "#fde68a", "🥂"),
    ("heart", "Love It", "#9f1239", "#fbcfe8", "💖"),
    ("laugh", "Haha!", "#92400e", "#fef08a", "😂"),
    ("blush", "Shy", "#be185d", "#fce7f3", "😊"),
    ("cool", "Smooth", "#1e3a8a", "#bae6fd", "😎"),
    ("coffee", "Coffee?", "#78350f", "#fed7aa", "☕"),
    ("sparkle", "Vibe", "#581c87", "#e9d5ff", "✨"),
    ("fire", "Lit!", "#9a3412", "#fdba74", "🔥"),
    ("mindblown", "Whoa!", "#312e81", "#c7d2fe", "🤯"),
    ("secret", "Secret", "#134e4a", "#a7f3d0", "🤫"),
    ("thumbsup", "Nice!", "#047857", "#d1fae5", "👍"),
]


def _load_font(size: int, emoji: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/seguiemj.ttf", "C:/Windows/Fonts/seguisym.ttf"]
        if emoji
        else ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def build_stickers() -> None:
    STICKERS_DIR.mkdir(parents=True, exist_ok=True)
    for sid, label, bg, accent, icon in STICKER_SPECS:
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" width="180" height="180">
  <defs>
    <linearGradient id="g_{sid}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{bg}"/>
      <stop offset="100%" stop-color="#111b21"/>
    </linearGradient>
  </defs>
  <rect x="8" y="8" width="164" height="164" rx="42" fill="url(#g_{sid})" stroke="{accent}" stroke-width="5"/>
  <circle cx="90" cy="72" r="42" fill="rgba(255,255,255,0.08)"/>
  <text x="90" y="88" font-size="54" text-anchor="middle" font-family="Segoe UI Emoji, Apple Color Emoji, Noto Color Emoji, sans-serif">{icon}</text>
  <rect x="28" y="124" width="124" height="32" rx="16" fill="{accent}"/>
  <text x="90" y="145" font-size="16" font-weight="800" text-anchor="middle" fill="#0b141a" font-family="Segoe UI, Arial, sans-serif">{label}</text>
</svg>
"""
        (STICKERS_DIR / f"{sid}.svg").write_text(svg, encoding="utf-8")


def _make_animated_gif(
    filename: str,
    bg_color: str,
    ring_color: str,
    title: str,
    sub: str,
    pulse_color: str,
) -> None:
    frames: list[Image.Image] = []
    size = 220
    font_title = _load_font(28, emoji=False)
    font_sub = _load_font(17, emoji=False)

    for step in range(12):
        t = step / 12.0 * 2 * math.pi
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Rounded card background
        draw.rounded_rectangle([(8, 8), (size - 8, size - 8)], radius=32, fill=bg_color, outline=ring_color, width=5)

        # Animated pulsing halo + orbiting dots
        pulse_r = int(42 + 12 * math.sin(t))
        cx, cy = size // 2, 86
        draw.ellipse(
            [(cx - pulse_r, cy - pulse_r), (cx + pulse_r, cy + pulse_r)],
            outline=pulse_color,
            width=4,
        )

        for k in range(3):
            angle = t + k * (2 * math.pi / 3)
            dx = int(cx + 58 * math.cos(angle))
            dy = int(cy + 58 * math.sin(angle))
            draw.ellipse([(dx - 6, dy - 6), (dx + 6, dy + 6)], fill=ring_color)

        # Bouncing center text
        y_off = int(5 * math.sin(t * 2))
        draw.text((cx, cy + y_off), title, fill="#ffffff", font=font_title, anchor="mm")

        # Bottom pill
        draw.rounded_rectangle([(26, 156), (size - 26, 192)], radius=18, fill=ring_color)
        draw.text((size // 2, 174), sub, fill="#0b141a", font=font_sub, anchor="mm")

        frames.append(img.convert("P", palette=Image.Palette.ADAPTIVE))

    frames[0].save(
        GIFS_DIR / f"{filename}.gif",
        save_all=True,
        append_images=frames[1:],
        duration=95,
        loop=0,
        disposal=2,
    )


def build_gifs() -> None:
    GIFS_DIR.mkdir(parents=True, exist_ok=True)
    gif_specs = [
        ("hello", "#0f766e", "#5eead4", "HELLO!", "Nice to meet you", "#2dd4bf"),
        ("heart", "#881337", "#fda4af", "HEART", "Sending good vibes", "#fb7185"),
        ("haha", "#78350f", "#fde047", "HAHA!", "Too funny!", "#facc15"),
        ("cheers", "#064e3b", "#6ee7b7", "CHEERS", "Bottle match!", "#34d399"),
        ("wow", "#312e81", "#a5b4fc", "WHOA!", "No way?!", "#818cf8"),
        ("fire", "#7c2d12", "#fdba74", "ON FIRE", "Great chat!", "#fb923c"),
        ("thinking", "#1e293b", "#93c5fd", "HMM...", "Tell me more", "#60a5fa"),
        ("thunder", "#111827", "#fde047", "ZAP!", "Message seen!", "#facc15"),
    ]
    for spec in gif_specs:
        _make_animated_gif(*spec)


if __name__ == "__main__":
    build_stickers()
    build_gifs()
    print(f"Generated {len(STICKER_SPECS)} stickers in {STICKERS_DIR}")
    print(f"Generated 8 animated GIFs in {GIFS_DIR}")
