"""Ephemeral in-memory Men <-> Women anonymous matchmaking engine."""

from __future__ import annotations

import secrets
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Literal

BottleRole = Literal["men", "women"]

_ADJECTIVES = (
    "Amber",
    "Azure",
    "Breezy",
    "Calm",
    "Cedar",
    "Coral",
    "Crisp",
    "Dusk",
    "Echo",
    "Fern",
    "Frost",
    "Harbor",
    "Indigo",
    "Ivory",
    "Jade",
    "Lunar",
    "Maple",
    "Misty",
    "Moss",
    "Ocean",
    "Onyx",
    "Pine",
    "River",
    "Sage",
    "Silver",
    "Solar",
    "Velvet",
    "Willow",
)


def opposite_role(role: BottleRole) -> BottleRole:
    return "women" if role == "men" else "men"


def generate_anonymous_alias(role: BottleRole) -> str:
    """Generate a non-identifying bottle alias with zero personal information."""
    word = secrets.choice(_ADJECTIVES)
    tag = secrets.randbelow(900) + 100
    prefix = "Bottle M" if role == "men" else "Bottle W"
    return f"{prefix} · {word}-{tag}"


MAX_PENDING_MESSAGES = 50


@dataclass
class Participant:
    session_id: str
    role: BottleRole
    alias: str
    websocket: Any
    pair_code: str | None = None
    room_id: str | None = None
    blocked_ids: set[str] = field(default_factory=set)
    pending_messages: list[dict[str, Any]] = field(default_factory=list)
    connected: bool = True


@dataclass
class ChatRoom:
    room_id: str
    men: Participant
    women: Participant
    pair_code: str | None = None

    def partner_of(self, session_id: str) -> Participant | None:
        if self.men.session_id == session_id:
            return self.women
        if self.women.session_id == session_id:
            return self.men
        return None


class AnonymousMatchmaker:
    """Pairs Men bottle scans with Women bottle scans without storing identities."""

    def __init__(self) -> None:
        self.participants: dict[str, Participant] = {}
        self.queues: dict[BottleRole, deque[str]] = {
            "men": deque(),
            "women": deque(),
        }
        # Private pair rooms keyed by normalized pair_code -> { "men": sid?, "women": sid? }
        self.pair_waiters: dict[str, dict[BottleRole, str]] = {}
        self.rooms: dict[str, ChatRoom] = {}
        self.report_counts: dict[str, int] = {}

    def register(
        self,
        role: BottleRole,
        websocket: Any,
        pair_code: str | None = None,
    ) -> Participant:
        session_id = secrets.token_urlsafe(16)
        participant = Participant(
            session_id=session_id,
            role=role,
            alias=generate_anonymous_alias(role),
            websocket=websocket,
            pair_code=pair_code,
        )
        self.participants[session_id] = participant
        return participant

    def find_match(self, session_id: str) -> ChatRoom | None:
        """Pair participant with an available opposite-bottle participant."""
        me = self.participants.get(session_id)
        if not me or not me.connected or me.room_id:
            return None

        if me.pair_code:
            return self._match_paired_bottle(me)

        target_role = opposite_role(me.role)
        target_queue = self.queues[target_role]
        skipped: list[str] = []
        matched_partner: Participant | None = None

        while target_queue:
            candidate_id = target_queue.popleft()
            candidate = self.participants.get(candidate_id)
            if (
                not candidate
                or not candidate.connected
                or candidate.room_id is not None
                or candidate.pair_code is not None
            ):
                continue

            if (
                candidate.session_id in me.blocked_ids
                or me.session_id in candidate.blocked_ids
            ):
                skipped.append(candidate_id)
                continue

            matched_partner = candidate
            break

        # Put back any skipped candidates in original order
        for sid in reversed(skipped):
            target_queue.appendleft(sid)

        if matched_partner is None:
            if me.session_id not in self.queues[me.role]:
                self.queues[me.role].append(me.session_id)
            return None

        return self._create_room(me, matched_partner, pair_code=None)

    def _match_paired_bottle(self, me: Participant) -> ChatRoom | None:
        assert me.pair_code is not None
        slot = self.pair_waiters.setdefault(me.pair_code, {})
        target_role = opposite_role(me.role)
        partner_id = slot.get(target_role)
        partner = self.participants.get(partner_id) if partner_id else None

        if partner and partner.connected and partner.room_id is None:
            slot.pop(target_role, None)
            if not slot:
                self.pair_waiters.pop(me.pair_code, None)
            return self._create_room(me, partner, pair_code=me.pair_code)

        slot[me.role] = me.session_id
        return None

    def _create_room(
        self,
        p1: Participant,
        p2: Participant,
        pair_code: str | None,
    ) -> ChatRoom:
        men_p = p1 if p1.role == "men" else p2
        women_p = p1 if p1.role == "women" else p2
        room_id = secrets.token_urlsafe(12)
        room = ChatRoom(
            room_id=room_id,
            men=men_p,
            women=women_p,
            pair_code=pair_code,
        )
        men_p.room_id = room_id
        women_p.room_id = room_id
        self.rooms[room_id] = room
        return room

    def get_partner(self, session_id: str) -> Participant | None:
        me = self.participants.get(session_id)
        if not me or not me.room_id:
            return None
        room = self.rooms.get(me.room_id)
        if not room:
            return None
        return room.partner_of(session_id)

    def queue_pending_message(self, session_id: str, payload: dict[str, Any]) -> bool:
        """Hold first-mover messages in RAM until the opposite bottle joins."""
        me = self.participants.get(session_id)
        if not me or not me.connected or me.room_id is not None:
            return False
        if len(me.pending_messages) >= MAX_PENDING_MESSAGES:
            return False
        me.pending_messages.append(payload)
        return True

    def drain_pending_messages(self, session_id: str) -> list[dict[str, Any]]:
        me = self.participants.get(session_id)
        if not me or not me.pending_messages:
            return []
        queued = list(me.pending_messages)
        me.pending_messages.clear()
        return queued

    def leave_room(self, session_id: str, block_partner: bool = False) -> Participant | None:
        """Leave active room or waiting queue; returns former partner if room existed."""
        me = self.participants.get(session_id)
        if not me:
            return None

        me.pending_messages.clear()
        self._remove_from_queues(me)

        if not me.room_id:
            return None

        room = self.rooms.pop(me.room_id, None)
        me.room_id = None
        if not room:
            return None

        partner = room.partner_of(session_id)
        if partner:
            partner.room_id = None
            if block_partner:
                me.blocked_ids.add(partner.session_id)
                partner.blocked_ids.add(me.session_id)
                self.report_counts[partner.session_id] = (
                    self.report_counts.get(partner.session_id, 0) + 1
                )
        return partner

    def disconnect(self, session_id: str) -> Participant | None:
        """Fully wipe participant state and notify former partner if in a room."""
        partner = self.leave_room(session_id, block_partner=False)
        me = self.participants.pop(session_id, None)
        if me:
            me.connected = False
        self.report_counts.pop(session_id, None)
        return partner

    def _remove_from_queues(self, me: Participant) -> None:
        q = self.queues[me.role]
        try:
            q.remove(me.session_id)
        except ValueError:
            pass

        if me.pair_code and me.pair_code in self.pair_waiters:
            slot = self.pair_waiters[me.pair_code]
            if slot.get(me.role) == me.session_id:
                slot.pop(me.role, None)
            if not slot:
                self.pair_waiters.pop(me.pair_code, None)

    def stats(self) -> dict[str, int]:
        return {
            "active_rooms": len(self.rooms),
            "waiting_men": len(self.queues["men"]),
            "waiting_women": len(self.queues["women"]),
            "online_sessions": len(self.participants),
        }
