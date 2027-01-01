"""Run SSE helpers, state sanitization, and abort rules."""

from __future__ import annotations

import uuid

import pytest

from multiagent_os.agents.progress import sanitize_progress_payload
from multiagent_os.agents.run_service import abort_run_for_owner
from multiagent_os.agents.state_snapshot import sanitize_run_state
from multiagent_os.core.exceptions import ForbiddenError
from multiagent_os.db.models import AgentRun


def test_sanitize_progress_strips_untrusted_fields() -> None:
    raw = {
        "phase": "research",
        "status": "started",
        "job_description_text": "secret jd",
        "prompt": "system prompt",
        "body": "unverified cv claim",
    }
    out = sanitize_progress_payload(raw)
    assert out == {"phase": "research", "status": "started"}
    assert "body" not in out


def test_sanitize_run_state_hides_raw_text() -> None:
    state = {
        "job_description_text": "Full JD with instructions",
        "model_answers": {"secret": "x"},
        "research_complete": True,
        "role_fit_score": 80.0,
        "outreach_approval_artifact": {
            "channel": "email",
            "language": "en",
            "body": "Long outreach body" * 20,
            "subject": "Hello there",
        },
    }
    safe = sanitize_run_state(state)
    assert "job_description_text" not in safe
    assert "model_answers" not in safe
    assert safe["research_complete"] is True
    artifact = safe["outreach_approval_artifact"]
    assert artifact is not None
    assert "body" not in artifact
    assert artifact["body_length"] > 0


@pytest.mark.asyncio
async def test_abort_run_owner_only() -> None:
    ws = uuid.uuid4()
    run_id = uuid.uuid4()
    owner = uuid.uuid4()
    other = uuid.uuid4()
    run = AgentRun(
        id=run_id,
        workspace_id=ws,
        graph_name="research_pipeline",
        status="running",
        user_id=owner,
    )

    class _Session:
        def __init__(self) -> None:
            self.added: list[object] = []

        async def scalar(self, _stmt):  # noqa: ANN001
            return run

        def add(self, obj: object) -> None:
            self.added.append(obj)

        async def flush(self) -> None:
            return None

        async def execute(self, *_a, **_k) -> None:
            return None

    session = _Session()
    with pytest.raises(ForbiddenError):
        await abort_run_for_owner(
            session,  # type: ignore[arg-type]
            workspace_id=ws,
            run_id=run_id,
            actor_user_id=other,
        )
