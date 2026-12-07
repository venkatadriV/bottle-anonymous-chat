"""Strict text-only and anonymity safety filters for Bottle Anonymous Chat."""

from __future__ import annotations

import re
import time
from collections import deque
from dataclasses import dataclass

from .catalog import GIF_CATALOG, STICKER_CATALOG

MAX_MESSAGE_LENGTH = 1000


def validate_media_item(kind: object, item_id: object) -> dict[str, str] | None:
    """Only allow cataloged built-in stickers and GIFs (never user-uploaded photos)."""
    if not isinstance(item_id, str):
        return None
    if kind == "sticker":
        item = STICKER_CATALOG.get(item_id)
        return item.to_dict() if item else None
    if kind == "gif":
        item = GIF_CATALOG.get(item_id)
        return item.to_dict() if item else None
    return None

# Blocks URLs, image/media data URIs, file paths, and common link shorteners
# so users cannot share images or trick others into clicking IP-tracking links.
_URL_PATTERN = re.compile(
    r"(?i)\b(?:https?://|ftp://|www\.|wa\.me/|t\.me/|bit\.ly/|tinyurl\.com/|grabify\.|iplogger\.)\S*"
)
_DOMAIN_LINK_PATTERN = re.compile(
    r"(?i)(?<![\w.])(?:[a-z0-9-]+\.)+(?:com|net|org|io|co|in|me|gg|ly|xyz|app|dev|live|link|click|pics|photo)(?:/\S*)?\b"
)
_DATA_URI_PATTERN = re.compile(r"(?i)\b(?:data|blob|javascript|vbscript)\s*:")
_MEDIA_EXT_PATTERN = re.compile(
    r"(?i)\.(?:png|jpe?g|gif|webp|svg|bmp|ico|heic|heif|avif|tiff|mp4|mov|avi|mkv|webm|mp3|wav|ogg|pdf)\b"
)
_HTML_TAG_PATTERN = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")
_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    cleaned_text: str = ""
    reason: str = ""


def sanitize_and_validate_message(raw_text: object) -> ValidationResult:
    """Validate incoming message is safe, plain text without images, HTML, or links."""
    if not isinstance(raw_text, str):
        return ValidationResult(ok=False, reason="Only plain text messages are allowed.")

    text = _CONTROL_CHAR_PATTERN.sub("", raw_text).strip()
    if not text:
        return ValidationResult(ok=False, reason="Message cannot be empty.")

    if len(text) > MAX_MESSAGE_LENGTH:
        return ValidationResult(
            ok=False,
            reason=f"Message is too long (max {MAX_MESSAGE_LENGTH} characters).",
        )

    if _DATA_URI_PATTERN.search(text):
        return ValidationResult(
            ok=False,
            reason="Embedded media or data payloads are blocked for your safety.",
        )

    if _HTML_TAG_PATTERN.search(text):
        return ValidationResult(
            ok=False,
            reason="HTML and markup tags are blocked for your safety.",
        )

    if _MEDIA_EXT_PATTERN.search(text):
        return ValidationResult(
            ok=False,
            reason="Image and media sharing is disabled in this anonymous chat.",
        )

    if _URL_PATTERN.search(text) or _DOMAIN_LINK_PATTERN.search(text):
        return ValidationResult(
            ok=False,
            reason="Links and URLs are blocked to protect your identity and prevent tracking.",
        )

    return ValidationResult(ok=True, cleaned_text=text)


def sanitize_pair_code(raw_pair: object) -> str | None:
    """Normalize optional physical bottle pair code (alphanumeric, dash, underscore)."""
    if not isinstance(raw_pair, str):
        return None
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "", raw_pair.strip())
    if not cleaned:
        return None
    return cleaned[:24].upper()


class SlidingWindowRateLimiter:
    """Simple per-session rate limiter to stop spam and message flooding."""

    def __init__(self, max_events: int = 6, window_seconds: float = 4.0) -> None:
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._timestamps: deque[float] = deque()

    def allow(self, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window_seconds
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()
        if len(self._timestamps) >= self.max_events:
            return False
        self._timestamps.append(ts)
        return True
