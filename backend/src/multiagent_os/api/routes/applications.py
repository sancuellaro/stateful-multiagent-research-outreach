"""Application Kanban API."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from multiagent_os.api.schemas.applications import (
    AddApplicationNoteRequest,
    ApplicationEventResponse,
    ApplicationKanbanBoardResponse,
    ApplicationKanbanCardResponse,
    ApplicationResponse,
    ApplicationStatsResponse,
    CreateApplicationRequest,
    MoveApplicationRequest,
    UpdateApplicationMetadataRequest,
)
from multiagent_os.applications import service as application_service
from multiagent_os.applications.constants import ACTOR_USER, ALL_STATUSES
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf
from multiagent_os.db.models import Application, Job

router = APIRouter(tags=["applications"])


def _app_response(app: Application) -> ApplicationResponse:
    return ApplicationResponse(
        id=str(app.id),
        job_id=str(app.job_id),
        company_id=str(app.company_id),
        status=app.status,
        version=app.version,
        user_notes=list(app.user_notes or []),
        contacts=list(app.contacts or []),
        next_action=app.next_action,
        due_at=app.due_at,
        follow_ups=list(app.follow_ups or []),
        approved_cv_version_id=(
            str(app.approved_cv_version_id) if app.approved_cv_version_id else None
        ),
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


def _parse_uuid(value: str) -> uuid.UUID:
    return uuid.UUID(value)


@router.get("/applications/stats")
async def applications_stats(
    ctx: TenantContext,
    session: DbSession,
) -> ApplicationStatsResponse:
    stats = await application_service.pipeline_stats(session, workspace_id=ctx.workspace_id)
    return ApplicationStatsResponse(**stats)


def _kanban_card(app: Application, job: Job) -> ApplicationKanbanCardResponse:
    base = _app_response(app)
    return ApplicationKanbanCardResponse(
        **base.model_dump(),
        job_title=job.title,
        company_name=job.company_name or "Unknown",
    )


@router.get("/applications/kanban")
async def kanban_board(
    ctx: TenantContext,
    session: DbSession,
) -> ApplicationKanbanBoardResponse:
    board = await application_service.list_kanban_board(session, workspace_id=ctx.workspace_id)
    columns = {
        status: [_kanban_card(app, job) for app, job in pairs] for status, pairs in board.items()
    }
    return ApplicationKanbanBoardResponse(columns=columns)


@router.get("/applications")
async def list_applications(
    ctx: TenantContext,
    session: DbSession,
    status: str = Query(..., description="Kanban column status"),
) -> list[ApplicationResponse]:
    rows = await application_service.list_by_status(
        session,
        workspace_id=ctx.workspace_id,
        status=status,
    )
    return [_app_response(row) for row in rows]


@router.post("/applications", dependencies=[Depends(verify_csrf)])
async def create_application(
    body: CreateApplicationRequest,
    ctx: TenantContext,
    session: DbSession,
) -> ApplicationResponse:
    row = await application_service.create_application(
        session,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        job_id=_parse_uuid(body.job_id),
    )
    return _app_response(row)


@router.get("/applications/{application_id}")
async def get_application(
    application_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> ApplicationResponse:
    row = await application_service.get_application(
        session,
        workspace_id=ctx.workspace_id,
        application_id=_parse_uuid(application_id),
    )
    return _app_response(row)


@router.post("/applications/{application_id}/move", dependencies=[Depends(verify_csrf)])
async def move_application(
    application_id: str,
    body: MoveApplicationRequest,
    ctx: TenantContext,
    session: DbSession,
) -> ApplicationResponse:
    if body.to_status not in ALL_STATUSES:
        from multiagent_os.core.exceptions import ConflictError

        raise ConflictError(f"Unknown status {body.to_status!r}")
    row = await application_service.move_application(
        session,
        workspace_id=ctx.workspace_id,
        application_id=_parse_uuid(application_id),
        to_status=body.to_status,
        actor_type=ACTOR_USER,
        actor_user_id=ctx.user.id,
        note=body.note,
        expected_version=body.expected_version,
    )
    return _app_response(row)


@router.post("/applications/{application_id}/notes", dependencies=[Depends(verify_csrf)])
async def add_application_note(
    application_id: str,
    body: AddApplicationNoteRequest,
    ctx: TenantContext,
    session: DbSession,
) -> ApplicationResponse:
    row = await application_service.add_note(
        session,
        workspace_id=ctx.workspace_id,
        application_id=_parse_uuid(application_id),
        user_id=ctx.user.id,
        text=body.text,
        expected_version=body.expected_version,
    )
    return _app_response(row)


@router.patch("/applications/{application_id}", dependencies=[Depends(verify_csrf)])
async def update_application_metadata(
    application_id: str,
    body: UpdateApplicationMetadataRequest,
    ctx: TenantContext,
    session: DbSession,
) -> ApplicationResponse:
    contacts_payload = (
        [entry.model_dump(mode="json") for entry in body.contacts] if body.contacts else None
    )
    follow_payload = (
        [entry.model_dump(mode="json") for entry in body.follow_ups] if body.follow_ups else None
    )
    row = await application_service.update_metadata(
        session,
        workspace_id=ctx.workspace_id,
        application_id=_parse_uuid(application_id),
        user_id=ctx.user.id,
        contacts=contacts_payload,
        next_action=body.next_action,
        due_at=body.due_at,
        follow_ups=follow_payload,
        expected_version=body.expected_version,
    )
    return _app_response(row)


@router.get("/applications/{application_id}/timeline")
async def application_timeline(
    application_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> list[ApplicationEventResponse]:
    events = await application_service.list_timeline(
        session,
        workspace_id=ctx.workspace_id,
        application_id=_parse_uuid(application_id),
    )
    return [
        ApplicationEventResponse(
            id=str(event.id),
            event_type=event.event_type,
            actor_type=event.actor_type,
            actor_user_id=str(event.actor_user_id) if event.actor_user_id else None,
            from_status=event.from_status,
            to_status=event.to_status,
            note=event.note,
            created_at=event.created_at,
        )
        for event in events
    ]
