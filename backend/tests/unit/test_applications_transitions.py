"""Unit tests for application status transitions."""

from __future__ import annotations

import uuid

import pytest

from multiagent_os.applications.constants import STATUS_APPLIED, STATUS_READY, STATUS_SAVED
from multiagent_os.applications.service import move_application
from multiagent_os.core.exceptions import ConflictError, ForbiddenError
from multiagent_os.db.models import Application


class _FakeScalars:
    def __init__(self, row: Application | None) -> None:
        self._row = row

    def all(self) -> list[Application]:
        return [self._row] if self._row else []


class _FakeSession:
    def __init__(self, app: Application) -> None:
        self._app = app
        self.events: list[object] = []

    async def scalar(self, _stmt: object) -> Application | None:
        return self._app

    def add(self, obj: object) -> None:
        self.events.append(obj)


@pytest.mark.asyncio
async def test_invalid_transition_returns_conflict() -> None:
    app = Application(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        job_id=uuid.uuid4(),
        company_id=uuid.uuid4(),
        status=STATUS_SAVED,
        version=1,
    )
    session = _FakeSession(app)
    with pytest.raises(ConflictError, match="not allowed"):
        await move_application(
            session,  # type: ignore[arg-type]
            workspace_id=app.workspace_id,
            application_id=app.id,
            to_status=STATUS_APPLIED,
            actor_type="user",
            actor_user_id=uuid.uuid4(),
            note=None,
            expected_version=1,
        )


@pytest.mark.asyncio
async def test_agent_cannot_mark_applied() -> None:
    app = Application(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        job_id=uuid.uuid4(),
        company_id=uuid.uuid4(),
        status=STATUS_READY,
        version=1,
    )
    session = _FakeSession(app)
    with pytest.raises(ForbiddenError, match="Only a user"):
        await move_application(
            session,  # type: ignore[arg-type]
            workspace_id=app.workspace_id,
            application_id=app.id,
            to_status=STATUS_APPLIED,
            actor_type="agent",
            actor_user_id=None,
            note=None,
            expected_version=1,
        )
