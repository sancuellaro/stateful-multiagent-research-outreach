"""Application Kanban service (tenant-scoped, explicit transitions)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.applications.constants import (
    ACTOR_USER,
    ALL_STATUSES,
    ALLOWED_TRANSITIONS,
    EVENT_METADATA,
    EVENT_NOTE,
    EVENT_STATUS_CHANGE,
    KANBAN_COLUMNS,
    STATUS_APPLIED,
    STATUS_SAVED,
    TERMINAL_STATUSES,
)
from multiagent_os.core.exceptions import ConflictError, CrossTenantAccessError, ForbiddenError
from multiagent_os.db.models import Application, ApplicationEvent, Company, Job

ActorType = Literal["user", "agent"]


def _assert_transition(*, from_status: str, to_status: str) -> None:
    if to_status not in ALL_STATUSES:
        raise ConflictError(f"Unknown status {to_status!r}")
    allowed = ALLOWED_TRANSITIONS.get(from_status, frozenset())
    if to_status not in allowed:
        raise ConflictError(
            f"Transition from {from_status!r} to {to_status!r} is not allowed",
            details={"from_status": from_status, "to_status": to_status},
        )


async def get_application(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    application_id: uuid.UUID,
) -> Application:
    return await _load_application(
        session,
        workspace_id=workspace_id,
        application_id=application_id,
    )


async def _load_application(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    application_id: uuid.UUID,
) -> Application:
    row = await session.scalar(
        select(Application).where(
            Application.workspace_id == workspace_id,
            Application.id == application_id,
        ),
    )
    if row is None:
        raise CrossTenantAccessError("Application not found")
    return row


async def _append_event(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    application_id: uuid.UUID,
    event_type: str,
    actor_type: ActorType,
    actor_user_id: uuid.UUID | None,
    from_status: str | None = None,
    to_status: str | None = None,
    note: str | None = None,
) -> ApplicationEvent:
    event = ApplicationEvent(
        workspace_id=workspace_id,
        application_id=application_id,
        event_type=event_type,
        actor_type=actor_type,
        actor_user_id=actor_user_id,
        from_status=from_status,
        to_status=to_status,
        note=note,
    )
    session.add(event)
    return event


def _check_version(app: Application, expected_version: int | None) -> None:
    if expected_version is None:
        return
    if app.version != expected_version:
        raise ConflictError(
            "Application was updated by another session",
            details={"current_version": app.version, "expected_version": expected_version},
        )


def _bump_version(app: Application) -> None:
    app.version += 1


async def create_application(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    job_id: uuid.UUID,
) -> Application:
    job = await session.scalar(
        select(Job).where(Job.workspace_id == workspace_id, Job.id == job_id),
    )
    if job is None:
        raise CrossTenantAccessError("Job not found")
    company_id = job.company_id
    if company_id is None:
        company = Company(workspace_id=workspace_id, name=job.company_name or "Unknown")
        session.add(company)
        await session.flush()
        company_id = company.id
    existing = await session.scalar(
        select(Application.id).where(
            Application.workspace_id == workspace_id,
            Application.job_id == job_id,
        ),
    )
    if existing is not None:
        raise ConflictError("An application already exists for this job")

    app = Application(
        workspace_id=workspace_id,
        job_id=job_id,
        company_id=company_id,
        status=STATUS_SAVED,
        version=1,
    )
    session.add(app)
    await session.flush()
    await _append_event(
        session,
        workspace_id=workspace_id,
        application_id=app.id,
        event_type=EVENT_STATUS_CHANGE,
        actor_type=ACTOR_USER,
        actor_user_id=user_id,
        from_status=None,
        to_status=STATUS_SAVED,
        note="Application created",
    )
    return app


async def list_kanban_board(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> dict[str, list[tuple[Application, Job]]]:
    rows = (
        await session.execute(
            select(Application, Job)
            .join(
                Job,
                (Job.workspace_id == Application.workspace_id) & (Job.id == Application.job_id),
            )
            .where(Application.workspace_id == workspace_id)
            .order_by(Application.updated_at.desc()),
        )
    ).all()
    board: dict[str, list[tuple[Application, Job]]] = {col: [] for col in KANBAN_COLUMNS}
    for app, job in rows:
        if app.status in board:
            board[app.status].append((app, job))
    return board


async def list_by_status(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    status: str,
) -> list[Application]:
    if status not in ALL_STATUSES:
        raise ConflictError(f"Unknown status {status!r}")
    return list(
        await session.scalars(
            select(Application)
            .where(Application.workspace_id == workspace_id, Application.status == status)
            .order_by(Application.updated_at.desc()),
        ),
    )


async def move_application(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    application_id: uuid.UUID,
    to_status: str,
    actor_type: ActorType,
    actor_user_id: uuid.UUID | None,
    note: str | None,
    expected_version: int | None,
) -> Application:
    if to_status == STATUS_APPLIED and actor_type != ACTOR_USER:
        raise ForbiddenError("Only a user may mark an application as applied")
    app = await _load_application(session, workspace_id=workspace_id, application_id=application_id)
    _check_version(app, expected_version)
    if app.status in TERMINAL_STATUSES:
        raise ConflictError(f"Application is in terminal status {app.status!r}")
    _assert_transition(from_status=app.status, to_status=to_status)
    from_status = app.status
    app.status = to_status
    _bump_version(app)
    await _append_event(
        session,
        workspace_id=workspace_id,
        application_id=app.id,
        event_type=EVENT_STATUS_CHANGE,
        actor_type=actor_type,
        actor_user_id=actor_user_id,
        from_status=from_status,
        to_status=to_status,
        note=note,
    )
    return app


async def add_note(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    application_id: uuid.UUID,
    user_id: uuid.UUID,
    text: str,
    expected_version: int | None,
) -> Application:
    stripped = text.strip()
    if not stripped:
        raise ConflictError("Note text is required")
    app = await _load_application(session, workspace_id=workspace_id, application_id=application_id)
    _check_version(app, expected_version)
    note_id = str(uuid.uuid4())
    entry = {
        "id": note_id,
        "text": stripped,
        "created_at": datetime.now(UTC).isoformat(),
    }
    notes = list(app.user_notes or [])
    notes.append(entry)
    app.user_notes = notes
    _bump_version(app)
    await _append_event(
        session,
        workspace_id=workspace_id,
        application_id=app.id,
        event_type=EVENT_NOTE,
        actor_type=ACTOR_USER,
        actor_user_id=user_id,
        note=stripped,
    )
    return app


async def update_metadata(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    application_id: uuid.UUID,
    user_id: uuid.UUID,
    contacts: list[dict[str, Any]] | None,
    next_action: str | None,
    due_at: datetime | None,
    follow_ups: list[dict[str, Any]] | None,
    expected_version: int | None,
) -> Application:
    app = await _load_application(session, workspace_id=workspace_id, application_id=application_id)
    _check_version(app, expected_version)
    if contacts is not None:
        app.contacts = contacts
    if next_action is not None:
        app.next_action = next_action.strip() or None
    if due_at is not None:
        app.due_at = due_at
    if follow_ups is not None:
        app.follow_ups = follow_ups
    _bump_version(app)
    await _append_event(
        session,
        workspace_id=workspace_id,
        application_id=app.id,
        event_type=EVENT_METADATA,
        actor_type=ACTOR_USER,
        actor_user_id=user_id,
        note="Metadata updated",
    )
    return app


async def list_timeline(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    application_id: uuid.UUID,
) -> list[ApplicationEvent]:
    await _load_application(session, workspace_id=workspace_id, application_id=application_id)
    return list(
        await session.scalars(
            select(ApplicationEvent)
            .where(
                ApplicationEvent.workspace_id == workspace_id,
                ApplicationEvent.application_id == application_id,
            )
            .order_by(ApplicationEvent.created_at.asc()),
        ),
    )


async def pipeline_stats(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> dict[str, Any]:
    count_rows = await session.execute(
        select(Application.status, func.count())
        .where(Application.workspace_id == workspace_id)
        .group_by(Application.status),
    )
    counts = {row[0]: int(row[1]) for row in count_rows.all()}
    by_column = {status: counts.get(status, 0) for status in ALL_STATUSES}
    now = datetime.now(UTC)
    apps = (
        await session.scalars(select(Application).where(Application.workspace_id == workspace_id))
    ).all()
    due: list[dict[str, Any]] = []
    overdue: list[dict[str, Any]] = []
    for app in apps:
        if app.due_at is not None:
            item = {
                "application_id": str(app.id),
                "job_id": str(app.job_id),
                "due_at": app.due_at.isoformat(),
                "kind": "next_action",
                "label": app.next_action,
            }
            if app.due_at <= now:
                overdue.append(item)
            else:
                due.append(item)
        for fu in app.follow_ups or []:
            due_raw = fu.get("due_at")
            if not due_raw:
                continue
            if fu.get("completed_at"):
                continue
            due_dt = datetime.fromisoformat(str(due_raw).replace("Z", "+00:00"))
            item = {
                "application_id": str(app.id),
                "job_id": str(app.job_id),
                "follow_up_id": fu.get("id"),
                "due_at": due_dt.isoformat(),
                "kind": "follow_up",
                "label": fu.get("action"),
            }
            if due_dt <= now:
                overdue.append(item)
            else:
                due.append(item)
    return {
        "by_column": by_column,
        "follow_ups_due": due,
        "follow_ups_overdue": overdue,
    }
