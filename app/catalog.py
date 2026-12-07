"""Catalog and on-demand renderer for 1,000 Stickers, 1,000 Animated GIFs, and Emojis."""

from __future__ import annotations

import html
import io
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# 50 expressions covering all moods, reactions, greetings, love, sadness, hype, and vibes
EXPRESSIONS: list[tuple[str, str, str, str, str, str]] = [
    # (key, label, category, emoji, face_mood, keywords)
    ("hey", "Hey There!", "Greetings", "👋", "happy", "hi hello wave greeting"),
    ("good_morning", "Good Morning", "Greetings", "☀️", "happy", "morning gm sunshine wake"),
    ("good_night", "Good Night", "Greetings", "🌙", "sleepy", "night gn sleep dream"),
    ("whats_up", "What's Up?", "Greetings", "🤙", "cool", "sup how are you chill"),
    ("miss_you", "Miss You", "Love", "🥺", "pleading", "miss longing cute"),
    ("love_you", "Big Love", "Love", "❤️", "heart", "love heart romance"),
    ("heart_eyes", "Adore You", "Love", "😍", "heart", "crush adore pretty handsome"),
    ("kiss", "Muah!", "Love", "😘", "wink", "kiss flirty romance"),
    ("blush", "Blushing", "Love", "😊", "blush", "shy cute sweet"),
    ("hug", "Warm Hug", "Love", "🤗", "happy", "hug comfort care"),
    ("flirt", "Smooth...", "Love", "😏", "smirk", "flirt smirk wink"),
    ("butterflies", "Butterflies", "Love", "🦋", "blush", "crush nervous excited"),
    ("haha", "Hahaha!", "Funny", "😂", "laugh", "lol funny haha lmao"),
    ("rofl", "Dying Laughing", "Funny", "🤣", "laugh", "rofl hilarious joke"),
    ("tease", "Just Kidding", "Funny", "😜", "wink", "jk playful silly tongue"),
    ("clown", "Silly Mood", "Funny", "🤡", "silly", "clown goofy funny"),
    ("oops", "Oops!", "Funny", "🤭", "blush", "oops giggle secret"),
    ("sarcastic", "Really Now?", "Funny", "🙄", "eyeroll", "sarcasm whatever side eye"),
    ("sad", "Feeling Low", "Mood", "😔", "sad", "sad down upset blue"),
    ("crying", "Crying", "Mood", "😭", "cry", "cry tears heartbroken"),
    ("heartbroken", "Ouch...", "Mood", "💔", "sad", "broken hurt pain"),
    ("lonely", "Need Company", "Mood", "🌧️", "sad", "lonely rain mood"),
    ("sorry", "I'm Sorry", "Mood", "🙏", "pleading", "sorry apologize please"),
    ("angry", "So Mad!", "Mood", "😡", "angry", "mad angry furious"),
    ("annoyed", "Ugh!", "Mood", "😤", "angry", "annoyed frustrated hmph"),
    ("shocked", "No Way!", "Reactions", "😱", "shock", "omg shocked surprised"),
    ("mind_blown", "Mind Blown", "Reactions", "🤯", "shock", "woah insane crazy"),
    ("thinking", "Hmm...", "Reactions", "🤔", "think", "think wonder curious"),
    ("confused", "Wait What?", "Reactions", "😵‍💫", "confused", "confused dizzy lost"),
    ("nervous", "Sweating", "Reactions", "😅", "nervous", "nervous awkward phew"),
    ("relieved", "Phew!", "Reactions", "😌", "calm", "calm relieved peace"),
    ("speechless", "Speechless", "Reactions", "😶", "blank", "quiet speechless awkward"),
    ("suspicious", "Sus...", "Reactions", "🤨", "smirk", "sus doubt eyebrow"),
    ("thumbs_up", "Nice One!", "Reactions", "👍", "happy", "good ok nice approve"),
    ("clap", "Bravo!", "Reactions", "👏", "happy", "clap congrats proud"),
    ("hundred", "100% Real", "Reactions", "💯", "cool", "100 facts true"),
    ("fire", "On Fire!", "Hype", "🔥", "cool", "lit hot amazing fire"),
    ("party", "Let's Party!", "Hype", "🥳", "happy", "celebrate party yay"),
    ("cheers", "Cheers!", "Hype", "🥂", "happy", "bottle cheers drink toast"),
    ("sparkle", "Main Vibe", "Hype", "✨", "happy", "sparkle magic glow"),
    ("star", "Superstar", "Hype", "🌟", "cool", "star shine awesome"),
    ("crown", "Royalty", "Hype", "👑", "cool", "king queen boss"),
    ("cool", "Too Cool", "Vibes", "😎", "cool", "sunglasses chill swag"),
    ("coffee", "Coffee Time", "Vibes", "☕", "calm", "coffee tea chat break"),
    ("music", "Vibing", "Vibes", "🎧", "calm", "song music listen chill"),
    ("sleepy", "So Sleepy", "Vibes", "😴", "sleepy", "tired yawn bed nap"),
    ("hungry", "Hungry!", "Vibes", "🍕", "happy", "food snack pizza eat"),
    ("secret", "Our Secret", "Vibes", "🤫", "wink", "shh secret whisper"),
    ("thunder", "SeenZap!", "Vibes", "⚡", "cool", "fast thunder zap seen"),
    ("wait", "On My Way", "Vibes", "⏳", "calm", "soon wait brb"),
]

# 20 distinct color & style themes -> 50 * 20 = 1,000 Stickers and 50 * 20 = 1,000 Animated GIFs
STYLE_THEMES: list[tuple[str, str, str, str, str]] = [
    # (style_key, style_name, bg1, bg2, accent)
    ("emerald", "Emerald", "#064e3b", "#0f172a", "#34d399"),
    ("teal", "Ocean Teal", "#0f766e", "#0b141a", "#5eead4"),
    ("rose", "Rose Blush", "#9f1239", "#1f121b", "#fda4af"),
    ("amber", "Golden", "#92400e", "#1c1308", "#fcd34d"),
    ("indigo", "Midnight", "#312e81", "#0f1024", "#a5b4fc"),
    ("violet", "Neon Violet", "#581c87", "#140b24", "#d8b4fe"),
    ("sky", "Sky Blue", "#0369a1", "#0a1929", "#7dd3fc"),
    ("coral", "Sunset Coral", "#9a3412", "#1e0f0a", "#fdba74"),
    ("pink", "Candy Pink", "#be185d", "#240a18", "#f9a8d4"),
    ("mint", "Fresh Mint", "#047857", "#071f17", "#6ee7b7"),
    ("crimson", "Ruby", "#991b1b", "#200909", "#fca5a5"),
    ("cyan", "Electric Cyan", "#155e75", "#081c24", "#67e8f9"),
    ("lime", "Zest Lime", "#3f6212", "#121c07", "#bef264"),
    ("plum", "Velvet Plum", "#701a75", "#1c091e", "#f0abfc"),
    ("slate", "Stealth Dark", "#1e293b", "#090d16", "#cbd5e1"),
    ("bronze", "Warm Mocha", "#78350f", "#1a0f08", "#fed7aa"),
    ("cobalt", "Cobalt", "#1e3a8a", "#09122b", "#93c5fd"),
    ("magenta", "Berry Pop", "#86198f", "#1e0821", "#f5d0fe"),
    ("jade", "Deep Jade", "#134e4a", "#071b1a", "#99f6e4"),
    ("solar", "Solar Gold", "#854d0e", "#1a1405", "#fde047"),
]


@dataclass(frozen=True)
class MediaItem:
    id: str
    kind: str  # "sticker" | "gif"
    label: str
    category: str
    emoji: str
    face_mood: str
    keywords: str
    bg1: str
    bg2: str
    accent: str
    motion_variant: int
    url: str

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "category": self.category,
            "url": self.url,
        }


def _build_catalog() -> tuple[dict[str, MediaItem], dict[str, MediaItem]]:
    stickers: dict[str, MediaItem] = {}
    gifs: dict[str, MediaItem] = {}

    for exp_idx, (exp_key, label, category, emoji, face_mood, keywords) in enumerate(EXPRESSIONS):
        for style_idx, (style_key, style_name, bg1, bg2, accent) in enumerate(STYLE_THEMES):
            s_id = f"{exp_key}__{style_key}"
            stickers[s_id] = MediaItem(
                id=s_id,
                kind="sticker",
                label=f"{label} ({style_name})",
                category=category,
                emoji=emoji,
                face_mood=face_mood,
                keywords=f"{keywords} {label.lower()} {category.lower()} {style_name.lower()}",
                bg1=bg1,
                bg2=bg2,
                accent=accent,
                motion_variant=style_idx % 5,
                url=f"/api/sticker/{s_id}.svg",
            )

            g_id = f"{exp_key}__{style_key}"
            gifs[g_id] = MediaItem(
                id=g_id,
                kind="gif",
                label=f"{label} ({style_name})",
                category=category,
                emoji=emoji,
                face_mood=face_mood,
                keywords=f"{keywords} {label.lower()} {category.lower()} {style_name.lower()}",
                bg1=bg1,
                bg2=bg2,
                accent=accent,
                motion_variant=(exp_idx + style_idx) % 5,
                url=f"/api/gif/{g_id}.gif",
            )

    return stickers, gifs


STICKER_CATALOG, GIF_CATALOG = _build_catalog()
CATEGORIES = ["All", "Greetings", "Love", "Funny", "Mood", "Reactions", "Hype", "Vibes"]

EMOJI_GROUPS: list[dict[str, object]] = [
    {
        "name": "Smileys",
        "emojis": list("😀😃😄😁😆😅😂🤣😊😇🙂🙃😉😌😍🥰😘😗😙😚😋😛😝😜🤪🤨🧐🤓😎🥸🤩🥳😏😒😞😔😟😕🙁☹️😣😖😫😩🥺😢😭😤😠😡🤬🤯😳🥵🥶😱😨😰😥😓🤗🤔🤭🤫🤥😶😐😑😬🙄😯😦😧😮😲🥱😴🤤😪😵🤐🥴🤢🤮🤧😷🤒🤕"),
    },
    {
        "name": "Love",
        "emojis": list("❤️🧡💛💚💙💜🖤🤍🤎💔❣️💕💞💓💗💖💘💝💟💌💋💍💐🌹🌷🌺🌸"),
    },
    {
        "name": "Gestures",
        "emojis": list("👋🤚🖐️✋🖖👌🤌🤏✌️🤞🤟🤘🤙👈👉👆🖕👇☝️👍👎✊👊🤛🤜👏🙌👐🤲🤝🙏✍️💅🤳💪"),
    },
    {
        "name": "Vibes",
        "emojis": list("🔥✨⚡💫🌟⭐💥🎉🎊🎈🎁🏆🥇🎯🎧🎵🎶🎬📸🕯️🌙☀️🌈☁️🌧️❄️🦋🍀"),
    },
    {
        "name": "Food",
        "emojis": list("☕🍵🧋🥤🍺🥂🍷🍸🍹🍕🍔🍟🌮🌯🍿🍩🍪🎂🍰🍫🍦🍓🍒🍑🥭🍍"),
    },
]


def query_catalog(
    kind: str,
    category: str = "All",
    q: str = "",
    offset: int = 0,
    limit: int = 48,
) -> dict[str, object]:
    source = GIF_CATALOG if kind == "gif" else STICKER_CATALOG
    cat_norm = category.strip().lower()
    q_norm = q.strip().lower()

    matched: list[dict[str, str]] = []
    for item in source.values():
        if cat_norm and cat_norm != "all" and item.category.lower() != cat_norm:
            continue
        if q_norm and q_norm not in item.keywords:
            continue
        matched.append(item.to_dict())

    safe_offset = max(0, offset)
    safe_limit = max(1, min(limit, 120))
    page = matched[safe_offset : safe_offset + safe_limit]

    return {
        "kind": kind,
        "total": len(matched),
        "offset": safe_offset,
        "limit": safe_limit,
        "has_more": safe_offset + safe_limit < len(matched),
        "items": page,
    }


@lru_cache(maxsize=512)
def render_sticker_svg(sticker_id: str) -> bytes | None:
    item = STICKER_CATALOG.get(sticker_id)
    if not item:
        return None
    short_label = item.label.split(" (")[0]
    escaped_label = html.escape(short_label)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" width="180" height="180">
  <defs>
    <linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{item.bg1}"/>
      <stop offset="100%" stop-color="{item.bg2}"/>
    </linearGradient>
  </defs>
  <rect x="8" y="8" width="164" height="164" rx="42" fill="url(#g)" stroke="{item.accent}" stroke-width="5"/>
  <circle cx="90" cy="70" r="42" fill="rgba(255,255,255,0.09)"/>
  <text x="90" y="88" font-size="54" text-anchor="middle" font-family="Segoe UI Emoji, Apple Color Emoji, Noto Color Emoji, sans-serif">{item.emoji}</text>
  <rect x="20" y="124" width="140" height="32" rx="16" fill="{item.accent}"/>
  <text x="90" y="145" font-size="15" font-weight="800" text-anchor="middle" fill="#0b141a" font-family="Segoe UI, Arial, sans-serif">{escaped_label}</text>
</svg>
"""
    return svg.encode("utf-8")


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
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


def _draw_expressive_face(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    mood: str,
    accent: str,
    phase: float,
) -> None:
    """Draw animated expressive cartoon face inside Pillow GIF frames."""
    r = 38
    # Head circle
    draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill="#fde047", outline=accent, width=3)

    # Blush cheeks for romantic / shy / happy moods
    if mood in ("blush", "heart", "happy", "pleading"):
        draw.ellipse([(cx - 28, cy + 2), (cx - 14, cy + 12)], fill="#fb7185")
        draw.ellipse([(cx + 14, cy + 2), (cx + 28, cy + 12)], fill="#fb7185")

    eye_y = cy - 10
    if mood == "cool":
        # Sunglasses
        draw.rounded_rectangle([(cx - 28, eye_y - 8), (cx - 4, eye_y + 8)], radius=4, fill="#0f172a")
        draw.rounded_rectangle([(cx + 4, eye_y - 8), (cx + 28, eye_y + 8)], radius=4, fill="#0f172a")
        draw.line([(cx - 4, eye_y - 2), (cx + 4, eye_y - 2)], fill="#0f172a", width=3)
    elif mood == "heart":
        # Pulsing heart eyes
        hr = int(7 + 2 * math.sin(phase * 2))
        for ex in (cx - 15, cx + 15):
            draw.ellipse([(ex - hr, eye_y - hr), (ex + hr, eye_y + hr)], fill="#e11d48")
    elif mood == "wink":
        draw.ellipse([(cx - 18, eye_y - 5), (cx - 10, eye_y + 5)], fill="#0f172a")
        draw.arc([(cx + 8, eye_y - 4), (cx + 22, eye_y + 6)], start=190, end=350, fill="#0f172a", width=3)
    elif mood == "sleepy":
        draw.arc([(cx - 22, eye_y - 2), (cx - 8, eye_y + 6)], start=10, end=170, fill="#0f172a", width=3)
        draw.arc([(cx + 8, eye_y - 2), (cx + 22, eye_y + 6)], start=10, end=170, fill="#0f172a", width=3)
    elif mood in ("laugh", "cry"):
        draw.line([(cx - 20, eye_y - 4), (cx - 10, eye_y + 2), (cx - 20, eye_y + 6)], fill="#0f172a", width=3)
        draw.line([(cx + 20, eye_y - 4), (cx + 10, eye_y + 2), (cx + 20, eye_y + 6)], fill="#0f172a", width=3)
        # Tears drop animation
        tear_y = int(eye_y + 10 + (phase / (2 * math.pi)) * 18)
        draw.ellipse([(cx - 24, tear_y), (cx - 16, tear_y + 10)], fill="#38bdf8")
        draw.ellipse([(cx + 16, tear_y), (cx + 24, tear_y + 10)], fill="#38bdf8")
    elif mood == "angry":
        draw.line([(cx - 22, eye_y - 9), (cx - 8, eye_y - 2)], fill="#0f172a", width=3)
        draw.line([(cx + 22, eye_y - 9), (cx + 8, eye_y - 2)], fill="#0f172a", width=3)
        draw.ellipse([(cx - 17, eye_y), (cx - 11, eye_y + 6)], fill="#0f172a")
        draw.ellipse([(cx + 11, eye_y), (cx + 17, eye_y + 6)], fill="#0f172a")
    else:
        draw.ellipse([(cx - 18, eye_y - 5), (cx - 10, eye_y + 5)], fill="#0f172a")
        draw.ellipse([(cx + 10, eye_y - 5), (cx + 18, eye_y + 5)], fill="#0f172a")

    # Mouth
    mouth_y = cy + 12
    if mood in ("happy", "heart", "blush", "cool"):
        draw.arc([(cx - 16, mouth_y - 8), (cx + 16, mouth_y + 12)], start=10, end=170, fill="#0f172a", width=3)
    elif mood == "laugh":
        draw.chord([(cx - 18, mouth_y - 6), (cx + 18, mouth_y + 16)], start=0, end=180, fill="#9f1239", outline="#0f172a", width=2)
    elif mood in ("sad", "cry", "angry", "pleading"):
        draw.arc([(cx - 14, mouth_y), (cx + 14, mouth_y + 14)], start=190, end=350, fill="#0f172a", width=3)
    elif mood == "shock":
        r_m = int(7 + 2 * math.sin(phase * 2))
        draw.ellipse([(cx - r_m, mouth_y - r_m + 4), (cx + r_m, mouth_y + r_m + 4)], fill="#0f172a")
    elif mood == "smirk":
        draw.arc([(cx - 8, mouth_y - 4), (cx + 18, mouth_y + 10)], start=10, end=150, fill="#0f172a", width=3)
    else:
        draw.line([(cx - 12, mouth_y + 4), (cx + 12, mouth_y + 4)], fill="#0f172a", width=3)


@lru_cache(maxsize=256)
def render_gif_bytes(gif_id: str) -> bytes | None:
    item = GIF_CATALOG.get(gif_id)
    if not item:
        return None

    short_label = item.label.split(" (")[0]
    font_sub = _load_font(16)
    size = 200
    frames: list[Image.Image] = []

    for step in range(10):
        t = step / 10.0 * 2 * math.pi
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        draw.rounded_rectangle(
            [(6, 6), (size - 6, size - 6)],
            radius=32,
            fill=item.bg1,
            outline=item.accent,
            width=4,
        )

        # Animated orbital particles / pulsing ring based on motion_variant
        cx = size // 2
        cy = 76 + int(5 * math.sin(t + item.motion_variant))
        pulse_r = int(48 + 8 * math.sin(t * 2))
        draw.ellipse(
            [(cx - pulse_r, 76 - pulse_r), (cx + pulse_r, 76 + pulse_r)],
            outline=item.accent,
            width=3,
        )

        orbit_count = 3 + (item.motion_variant % 3)
        for k in range(orbit_count):
            ang = t + k * (2 * math.pi / orbit_count)
            dx = int(cx + 62 * math.cos(ang))
            dy = int(76 + 52 * math.sin(ang))
            draw.ellipse([(dx - 5, dy - 5), (dx + 5, dy + 5)], fill=item.accent)

        _draw_expressive_face(draw, cx, cy, item.face_mood, item.accent, t)

        # Bottom label pill
        draw.rounded_rectangle([(20, 146), (size - 20, 180)], radius=17, fill=item.accent)
        draw.text((size // 2, 163), short_label, fill="#0b141a", font=font_sub, anchor="mm")

        frames.append(img.convert("P", palette=Image.Palette.ADAPTIVE))

    buf = io.BytesIO()
    frames[0].save(
        buf,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=90,
        loop=0,
        disposal=2,
    )
    return buf.getvalue()
