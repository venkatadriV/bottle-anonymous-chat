"""Automated tests for safety filters, matchmaking, HTTP routes, and WebSockets."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from app.matcher import AnonymousMatchmaker
from app.safety import SlidingWindowRateLimiter, sanitize_and_validate_message


class _DummyWS:
    pass


def test_safety_allows_plain_text_and_emojis() -> None:
    res = sanitize_and_validate_message("Hello! Nice bottle 😊 How is your day?")
    assert res.ok is True
    assert res.cleaned_text == "Hello! Nice bottle 😊 How is your day?"


def test_safety_blocks_images_links_html_and_data_uris() -> None:
    blocked_inputs = [
        "",
        "   ",
        "x" * 1001,
        "https://example.com/photo.jpg",
        "Check out www.grabify.link/abc",
        "Look at image.png",
        "data:image/png;base64,iVBORw0KGgo=",
        "<img src=x onerror=alert(1)>",
        "<script>alert(1)</script>",
        "visit example.com for pics",
    ]
    for payload in blocked_inputs:
        res = sanitize_and_validate_message(payload)
        assert res.ok is False, f"Expected payload to be blocked: {payload!r}"


def test_rate_limiter_enforces_window() -> None:
    limiter = SlidingWindowRateLimiter(max_events=3, window_seconds=5.0)
    assert limiter.allow(now=1.0) is True
    assert limiter.allow(now=1.5) is True
    assert limiter.allow(now=2.0) is True
    assert limiter.allow(now=2.5) is False
    assert limiter.allow(now=6.5) is True


def test_matchmaker_pairs_men_and_women_and_respects_blocks() -> None:
    mm = AnonymousMatchmaker()
    m1 = mm.register("men", _DummyWS())
    m2 = mm.register("men", _DummyWS())
    w1 = mm.register("women", _DummyWS())

    # Two men cannot match with each other
    assert mm.find_match(m1.session_id) is None
    assert mm.find_match(m2.session_id) is None

    # First woman matches with first waiting man (m1)
    room = mm.find_match(w1.session_id)
    assert room is not None
    assert room.men.session_id == m1.session_id
    assert room.women.session_id == w1.session_id

    # m1 reports w1 -> they must never match again even if both search
    former = mm.leave_room(m1.session_id, block_partner=True)
    assert former is not None and former.session_id == w1.session_id
    assert mm.find_match(m1.session_id) is None

    # w1 searches again -> matches with m2 instead of blocked m1
    room2 = mm.find_match(w1.session_id)
    assert room2 is not None
    assert room2.men.session_id == m2.session_id


def test_matchmaker_paired_bottle_mode_isolates_rooms() -> None:
    mm = AnonymousMatchmaker()
    m_pair1 = mm.register("men", _DummyWS(), pair_code="PAIR1")
    w_random = mm.register("women", _DummyWS(), pair_code=None)
    w_pair2 = mm.register("women", _DummyWS(), pair_code="PAIR2")
    w_pair1 = mm.register("women", _DummyWS(), pair_code="PAIR1")

    assert mm.find_match(m_pair1.session_id) is None
    assert mm.find_match(w_random.session_id) is None
    assert mm.find_match(w_pair2.session_id) is None

    room = mm.find_match(w_pair1.session_id)
    assert room is not None
    assert room.men.session_id == m_pair1.session_id
    assert room.women.session_id == w_pair1.session_id
    assert room.pair_code == "PAIR1"


def test_http_routes_qr_generation_and_security_headers() -> None:
    app = create_app()
    client = TestClient(app)

    for path in ("/", "/scan/men", "/scan/women", "/qr"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.headers["referrer-policy"] == "no-referrer"
        assert resp.headers["x-frame-options"] == "DENY"
        assert "object-src 'none'" in resp.headers["content-security-policy"]

    qr_men = client.get("/api/qr/men?base_url=https://bottle.example")
    assert qr_men.status_code == 200
    assert qr_men.headers["content-type"] == "image/png"
    assert qr_men.content.startswith(b"\x89PNG")

    card_women = client.get("/api/qr-card/women?base_url=https://bottle.example")
    assert card_women.status_code == 200
    assert card_women.headers["content-type"] == "image/png"
    assert card_women.content.startswith(b"\x89PNG")


def test_websocket_end_to_end_chat_and_image_blocking() -> None:
    app = create_app()
    client = TestClient(app)

    with client.websocket_connect("/ws?role=men") as ws_men:
        men_session = ws_men.receive_json()
        assert men_session["type"] == "session"
        assert men_session["role"] == "men"
        men_waiting = ws_men.receive_json()
        assert men_waiting["type"] == "waiting"

        with client.websocket_connect("/ws?role=women") as ws_women:
            women_session = ws_women.receive_json()
            assert women_session["type"] == "session"
            assert women_session["role"] == "women"

            women_matched = ws_women.receive_json()
            men_matched = ws_men.receive_json()
            assert women_matched["type"] == "matched"
            assert men_matched["type"] == "matched"
            assert men_matched["partner_alias"] == women_session["alias"]
            assert women_matched["partner_alias"] == men_session["alias"]

            # Valid plain text message flows through
            ws_men.send_json({"type": "message", "text": "Hi from Men bottle!", "client_id": "c1"})
            delivered = ws_men.receive_json()
            assert delivered["type"] == "delivered"
            assert delivered["client_id"] == "c1"

            received = ws_women.receive_json()
            assert received["type"] == "message"
            assert received["text"] == "Hi from Men bottle!"

            # Binary frame (image/file attempt) is strictly blocked
            ws_men.send_bytes(b"\x89PNG\r\n\x1a\n")
            blocked_bin = ws_men.receive_json()
            assert blocked_bin["type"] == "blocked"

            # Image URL & HTML payload are blocked and never reach partner
            ws_women.send_json({"type": "message", "text": "https://evil.com/pic.png", "client_id": "c2"})
            blocked_url = ws_women.receive_json()
            assert blocked_url["type"] == "blocked"

            ws_women.send_json({"type": "message", "text": "<img src=x>", "client_id": "c3"})
            blocked_html = ws_women.receive_json()
            assert blocked_html["type"] == "blocked"


def test_first_mover_queue_stickers_gifs_and_seen_thunder_receipts() -> None:
    app = create_app()
    client = TestClient(app)

    catalog = client.get("/api/media-catalog?kind=sticker&limit=48").json()
    assert catalog["total_stickers"] == 1000
    assert catalog["total_gifs"] == 1000
    assert len(catalog["emoji_groups"]) >= 5
    assert len(catalog["items"]) == 48

    # Category + keyword search filters across expressions
    love_gifs = client.get("/api/media-catalog?kind=gif&category=Love&q=butterflies").json()
    assert love_gifs["total"] == 20
    first_sticker_id = catalog["items"][0]["id"]
    first_gif_id = love_gifs["items"][0]["id"]

    # Dynamic sticker SVG & animated GIF endpoints render cleanly and reject unknown IDs
    svg_resp = client.get(f"/api/sticker/{first_sticker_id}.svg")
    assert svg_resp.status_code == 200
    assert b"<svg" in svg_resp.content

    gif_resp = client.get(f"/api/gif/{first_gif_id}.gif")
    assert gif_resp.status_code == 200
    assert gif_resp.content.startswith(b"GIF8")

    assert client.get("/api/sticker/nonexistent.svg").status_code == 404

    # Men scans first and immediately sends a text + sticker + GIF before Women joins
    with client.websocket_connect("/ws?role=men") as ws_men:
        assert ws_men.receive_json()["type"] == "session"
        assert ws_men.receive_json()["type"] == "waiting"

        ws_men.send_json({"type": "message", "text": "First text while waiting!", "client_id": "q1"})
        d1 = ws_men.receive_json()
        assert d1["type"] == "delivered" and d1["queued"] is True

        ws_men.send_json({"type": "sticker", "id": first_sticker_id, "client_id": "q2"})
        d2 = ws_men.receive_json()
        assert d2["type"] == "delivered" and d2["queued"] is True

        ws_men.send_json({"type": "gif", "id": first_gif_id, "client_id": "q3"})
        d3 = ws_men.receive_json()
        assert d3["type"] == "delivered" and d3["queued"] is True

        # Arbitrary unknown sticker ID must be blocked
        ws_men.send_json({"type": "sticker", "id": "../evil.png", "client_id": "q4"})
        assert ws_men.receive_json()["type"] == "blocked"

        # Now Women joins -> both match and Women immediately receives q1, q2, q3
        with client.websocket_connect("/ws?role=women") as ws_women:
            assert ws_women.receive_json()["type"] == "session"
            assert ws_women.receive_json()["type"] == "matched"
            assert ws_men.receive_json()["type"] == "matched"

            m1 = ws_women.receive_json()
            m2 = ws_women.receive_json()
            m3 = ws_women.receive_json()
            assert m1["type"] == "message" and m1["text"] == "First text while waiting!"
            assert m2["type"] == "sticker" and m2["media_id"] == first_sticker_id
            assert m3["type"] == "gif" and m3["media_id"] == first_gif_id

            # Women marks all 3 seen -> Men receives seen event (for Thunder ⚡ mark)
            ws_women.send_json({"type": "seen", "msg_ids": [m1["msg_id"], m2["msg_id"], m3["msg_id"]]})
            seen_evt = ws_men.receive_json()
            assert seen_evt["type"] == "seen"
            assert seen_evt["msg_ids"] == ["q1", "q2", "q3"]
