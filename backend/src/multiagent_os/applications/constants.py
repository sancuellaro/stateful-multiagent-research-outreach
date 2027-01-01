"""Application pipeline statuses and allowed transitions."""

from __future__ import annotations

from typing import Literal

STATUS_SAVED = "saved"
STATUS_PREPARING = "preparing"
STATUS_READY = "ready"
STATUS_APPLIED = "applied"
STATUS_SCREENING = "screening"
STATUS_INTERVIEW = "interview"
STATUS_OFFER = "offer"
STATUS_REJECTED = "rejected"
STATUS_WITHDRAWN = "withdrawn"

ALL_STATUSES: frozenset[str] = frozenset(
    {
        STATUS_SAVED,
        STATUS_PREPARING,
        STATUS_READY,
        STATUS_APPLIED,
        STATUS_SCREENING,
        STATUS_INTERVIEW,
        STATUS_OFFER,
        STATUS_REJECTED,
        STATUS_WITHDRAWN,
    },
)

KANBAN_COLUMNS: tuple[str, ...] = (
    STATUS_SAVED,
    STATUS_PREPARING,
    STATUS_READY,
    STATUS_APPLIED,
    STATUS_SCREENING,
    STATUS_INTERVIEW,
    STATUS_OFFER,
)

TERMINAL_STATUSES: frozenset[str] = frozenset({STATUS_REJECTED, STATUS_WITHDRAWN})

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    STATUS_SAVED: frozenset({STATUS_PREPARING, STATUS_REJECTED, STATUS_WITHDRAWN}),
    STATUS_PREPARING: frozenset(
        {STATUS_SAVED, STATUS_READY, STATUS_REJECTED, STATUS_WITHDRAWN},
    ),
    STATUS_READY: frozenset({STATUS_PREPARING, STATUS_APPLIED, STATUS_REJECTED, STATUS_WITHDRAWN}),
    STATUS_APPLIED: frozenset({STATUS_SCREENING, STATUS_REJECTED, STATUS_WITHDRAWN}),
    STATUS_SCREENING: frozenset({STATUS_INTERVIEW, STATUS_REJECTED, STATUS_WITHDRAWN}),
    STATUS_INTERVIEW: frozenset({STATUS_OFFER, STATUS_REJECTED, STATUS_WITHDRAWN}),
    STATUS_OFFER: frozenset({STATUS_WITHDRAWN}),
    STATUS_REJECTED: frozenset(),
    STATUS_WITHDRAWN: frozenset(),
}

ActorType = Literal["user", "agent"]

ACTOR_USER: ActorType = "user"
ACTOR_AGENT: ActorType = "agent"

EVENT_STATUS_CHANGE = "status_change"
EVENT_NOTE = "note"
EVENT_METADATA = "metadata"
