"""FastAPI server & WebSocket relay for Bottle Anonymous Chat."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from .catalog import (
    CATEGORIES,
    EMOJI_GROUPS,
    GIF_CATALOG,
    STICKER_CATALOG,
    query_catalog,
    render_gif_bytes,
    render_sticker_svg,
)
from .matcher import AnonymousMatchmaker, BottleRole, ChatRoom, Participant
from .qr_generator import (
    build_scan_url,
    detect_local_ip,
    generate_bottle_card_png,
    generate_qr_png,
)
from .safety import (
    SlidingWindowRateLimiter,
    sanitize_and_validate_message,
    sanitize_pair_code,
    validate_media_item,
)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"


class PrivacySecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add strict headers to protect anonymity and block external media injection."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith(("/api/sticker/", "/api/gif/", "/static/")):
            response.headers["Cache-Control"] = "public, max-age=86400"
        else:
            response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; "
            "connect-src 'self' ws: wss:; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'"
        )
        return response


def create_app() -> FastAPI:
    app = FastAPI(title="Bottle Anonymous Chat", docs_url=None, redoc_url=None)
    app.add_middleware(PrivacySecurityHeadersMiddleware)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    matcher = AnonymousMatchmaker()
    app.state.matcher = matcher

    def _read_template(name: str) -> str:
        return (TEMPLATES_DIR / name).read_text(encoding="utf-8")

    @app.get("/", response_class=HTMLResponse)
    async def home() -> HTMLResponse:
        return HTMLResponse(_read_template("index.html"))

    @app.get("/scan/{role}", response_class=HTMLResponse)
    async def scan_bottle(
        role: Literal["men", "women"],
        pair: str | None = Query(default=None),
    ) -> HTMLResponse:
        # Render WhatsApp-like chat page; query params are read safely client-side
        _ = (role, pair)
        return HTMLResponse(_read_template("chat.html"))

    @app.get("/qr", response_class=HTMLResponse)
    async def qr_studio() -> HTMLResponse:
        return HTMLResponse(_read_template("qr.html"))

    @app.get("/api/health")
    async def health() -> JSONResponse:
        return JSONResponse(
            {
                "status": "ok",
                "lan_ip": detect_local_ip(),
                **matcher.stats(),
            }
        )

    @app.get("/api/media-catalog")
    async def media_catalog(
        kind: Literal["sticker", "gif"] = Query(default="sticker"),
        category: str = Query(default="All"),
        q: str = Query(default=""),
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=48, ge=1, le=120),
    ) -> JSONResponse:
        page = query_catalog(kind=kind, category=category, q=q, offset=offset, limit=limit)
        return JSONResponse(
            {
                **page,
                "total_stickers": len(STICKER_CATALOG),
                "total_gifs": len(GIF_CATALOG),
                "categories": CATEGORIES,
                "emoji_groups": EMOJI_GROUPS,
            }
        )

    @app.get("/api/sticker/{sticker_id}.svg")
    async def get_sticker_svg(sticker_id: str) -> Response:
        svg = render_sticker_svg(sticker_id)
        if svg is None:
            return Response(status_code=404)
        return Response(content=svg, media_type="image/svg+xml")

    @app.get("/api/gif/{gif_id}.gif")
    async def get_gif_asset(gif_id: str) -> Response:
        gif = render_gif_bytes(gif_id)
        if gif is None:
            return Response(status_code=404)
        return Response(content=gif, media_type="image/gif")

    @app.get("/api/qr/{role}")
    async def get_qr_png(
        role: BottleRole,
        request: Request,
        base_url: str | None = Query(default=None),
        pair: str | None = Query(default=None),
    ) -> Response:
        resolved_base = (base_url or str(request.base_url)).rstrip("/")
        clean_pair = sanitize_pair_code(pair)
        target_url = build_scan_url(resolved_base, role, clean_pair)
        png = generate_qr_png(target_url)
        return Response(content=png, media_type="image/png")

    @app.get("/api/qr-card/{role}")
    async def get_qr_card_png(
        role: BottleRole,
        request: Request,
        base_url: str | None = Query(default=None),
        pair: str | None = Query(default=None),
    ) -> Response:
        resolved_base = (base_url or str(request.base_url)).rstrip("/")
        clean_pair = sanitize_pair_code(pair)
        target_url = build_scan_url(resolved_base, role, clean_pair)
        png = generate_bottle_card_png(target_url, role, clean_pair)
        filename = f"{role}_bottle_sticker.png"
        return Response(
            content=png,
            media_type="image/png",
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )

    @app.websocket("/ws")
    async def websocket_chat(
        websocket: WebSocket,
        role: Literal["men", "women"] = Query(...),
        pair: str | None = Query(default=None),
    ) -> None:
        await websocket.accept()
        clean_pair = sanitize_pair_code(pair)
        me = matcher.register(role=role, websocket=websocket, pair_code=clean_pair)
        limiter = SlidingWindowRateLimiter(max_events=6, window_seconds=4.0)

        await _send_json(
            me,
            {
                "type": "session",
                "role": me.role,
                "alias": me.alias,
                "pair_code": me.pair_code,
            },
        )
        await _attempt_match_and_notify(matcher, me)

        try:
            while True:
                raw_msg = await websocket.receive()
                msg_type = raw_msg.get("type")
                if msg_type == "websocket.disconnect":
                    break

                # Strictly reject any binary payload (blocks image/file transfers)
                if raw_msg.get("bytes") is not None:
                    await _send_json(
                        me,
                        {
                            "type": "blocked",
                            "reason": "Binary files and images are strictly blocked.",
                        },
                    )
                    continue

                raw_text = raw_msg.get("text")
                if raw_text is None:
                    continue

                try:
                    payload = json.loads(raw_text)
                except json.JSONDecodeError:
                    await _send_json(
                        me,
                        {"type": "blocked", "reason": "Invalid message format."},
                    )
                    continue

                if not isinstance(payload, dict):
                    continue

                action = payload.get("type")

                if action == "ping":
                    await _send_json(me, {"type": "pong"})
                    continue

                if action == "typing":
                    partner = matcher.get_partner(me.session_id)
                    if partner and partner.connected:
                        await _send_json(
                            partner,
                            {"type": "typing", "is_typing": bool(payload.get("is_typing"))},
                        )
                    continue

                if action == "next_match":
                    former_partner = matcher.leave_room(me.session_id, block_partner=False)
                    if former_partner and former_partner.connected:
                        await _send_json(
                            former_partner,
                            {
                                "type": "partner_left",
                                "reason": "The other bottle ended this chat.",
                            },
                        )
                    await _attempt_match_and_notify(matcher, me)
                    continue

                if action == "report":
                    former_partner = matcher.leave_room(me.session_id, block_partner=True)
                    if former_partner and former_partner.connected:
                        await _send_json(
                            former_partner,
                            {
                                "type": "partner_left",
                                "reason": "Chat closed by safety disconnect.",
                            },
                        )
                    await _send_json(
                        me,
                        {
                            "type": "system_notice",
                            "text": "User blocked and chat wiped. Looking for a safe new match...",
                        },
                    )
                    await _attempt_match_and_notify(matcher, me)
                    continue

                if action == "seen":
                    partner = matcher.get_partner(me.session_id)
                    raw_ids = payload.get("msg_ids")
                    if partner and partner.connected and isinstance(raw_ids, list):
                        clean_ids = [
                            str(mid)[:48]
                            for mid in raw_ids[:50]
                            if isinstance(mid, str) and mid.strip()
                        ]
                        if clean_ids:
                            await _send_json(
                                partner,
                                {"type": "seen", "msg_ids": clean_ids},
                            )
                    continue

                if action in ("message", "sticker", "gif"):
                    if not limiter.allow():
                        await _send_json(
                            me,
                            {
                                "type": "blocked",
                                "reason": "You are sending messages too fast. Please wait a moment.",
                            },
                        )
                        continue

                    timestamp = datetime.now(timezone.utc).isoformat()
                    client_msg_id = str(payload.get("client_id", ""))[:48]
                    outbound: dict | None = None

                    if action == "message":
                        result = sanitize_and_validate_message(payload.get("text"))
                        if not result.ok:
                            await _send_json(
                                me,
                                {"type": "blocked", "reason": result.reason},
                            )
                            continue
                        outbound = {
                            "type": "message",
                            "msg_id": client_msg_id,
                            "text": result.cleaned_text,
                            "sender_alias": me.alias,
                            "timestamp": timestamp,
                        }
                    else:
                        media = validate_media_item(action, payload.get("id"))
                        if media is None:
                            await _send_json(
                                me,
                                {
                                    "type": "blocked",
                                    "reason": "Only built-in stickers and GIFs are allowed.",
                                },
                            )
                            continue
                        outbound = {
                            "type": action,
                            "msg_id": client_msg_id,
                            "media_id": media["id"],
                            "label": media["label"],
                            "url": media["url"],
                            "sender_alias": me.alias,
                            "timestamp": timestamp,
                        }

                    partner = matcher.get_partner(me.session_id)
                    if partner and partner.connected:
                        await _send_json(partner, outbound)
                        await _send_json(
                            me,
                            {
                                "type": "delivered",
                                "client_id": client_msg_id,
                                "queued": False,
                                "timestamp": timestamp,
                            },
                        )
                    else:
                        queued = matcher.queue_pending_message(me.session_id, outbound)
                        if not queued:
                            await _send_json(
                                me,
                                {
                                    "type": "blocked",
                                    "reason": "Waiting queue limit reached (50 messages). Wait for your match.",
                                },
                            )
                            continue
                        await _send_json(
                            me,
                            {
                                "type": "delivered",
                                "client_id": client_msg_id,
                                "queued": True,
                                "timestamp": timestamp,
                            },
                        )
                    continue
        except WebSocketDisconnect:
            pass
        finally:
            former_partner = matcher.disconnect(me.session_id)
            if former_partner and former_partner.connected:
                await _send_json(
                    former_partner,
                    {
                        "type": "partner_left",
                        "reason": "The other bottle disconnected. Chat wiped.",
                    },
                )

    return app


async def _attempt_match_and_notify(
    matcher: AnonymousMatchmaker,
    me: Participant,
) -> None:
    room: ChatRoom | None = matcher.find_match(me.session_id)
    if room is None:
        await _send_json(
            me,
            {
                "type": "waiting",
                "waiting_for": "women" if me.role == "men" else "men",
                "pair_code": me.pair_code,
            },
        )
        return

    for person, partner in ((room.men, room.women), (room.women, room.men)):
        await _send_json(
            person,
            {
                "type": "matched",
                "partner_alias": partner.alias,
                "partner_role": partner.role,
                "pair_code": room.pair_code,
            },
        )

    # Flush any messages/stickers/GIFs sent while waiting before the partner joined
    for sender, receiver in ((room.men, room.women), (room.women, room.men)):
        for queued_msg in matcher.drain_pending_messages(sender.session_id):
            await _send_json(receiver, queued_msg)


async def _send_json(participant: Participant, data: dict) -> None:
    if not participant.connected:
        return
    try:
        await participant.websocket.send_json(data)
    except Exception:
        participant.connected = False


app = create_app()
