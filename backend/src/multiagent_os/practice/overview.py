"""Practice overview: question sets from study briefs and mock-session weak spots."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import AgentRun, KnowledgeDoc
from multiagent_os.knowledge.source_types import STUDY_BRIEF_SOURCE_TYPE, WEAK_SPOT_SOURCE_TYPE


async def build_practice_overview(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> dict[str, Any]:
    briefs = (
        await session.scalars(
            select(KnowledgeDoc)
            .where(
                KnowledgeDoc.workspace_id == workspace_id,
                KnowledgeDoc.source_type == STUDY_BRIEF_SOURCE_TYPE,
            )
            .order_by(KnowledgeDoc.created_at.desc())
            .limit(20),
        )
    ).all()

    question_sets: list[dict[str, Any]] = []
    for doc in briefs:
        title = doc.title
        question_count = 0
        try:
            payload = json.loads(doc.body_text or "{}")
            content = payload.get("content") or payload
            title = str(content.get("opportunity_title") or doc.title)
            iq = content.get("interview_questions") or []
            if isinstance(iq, list):
                question_count = len(iq)
        except json.JSONDecodeError:
            pass
        question_sets.append(
            {
                "id": str(doc.id),
                "title": title,
                "source": "study_brief",
                "question_count": question_count,
                "doc_id": str(doc.id),
            },
        )

    weak_docs = (
        await session.scalars(
            select(KnowledgeDoc)
            .where(
                KnowledgeDoc.workspace_id == workspace_id,
                KnowledgeDoc.source_type == WEAK_SPOT_SOURCE_TYPE,
            )
            .order_by(KnowledgeDoc.created_at.desc())
            .limit(100),
        )
    ).all()

    sessions: dict[str, dict[str, Any]] = {}
    for doc in weak_docs:
        try:
            payload = json.loads(doc.body_text or "{}")
        except json.JSONDecodeError:
            continue
        sid = str(payload.get("session_id") or doc.source_ref_id or doc.id)
        bucket = sessions.setdefault(
            sid,
            {
                "session_id": sid,
                "opportunity_title": payload.get("opportunity_title"),
                "weak_spots": [],
                "last_recorded_at": doc.created_at.isoformat() if doc.created_at else None,
            },
        )
        bucket["weak_spots"].append(str(payload.get("topic") or doc.title))

    runs = (
        await session.scalars(
            select(AgentRun)
            .where(AgentRun.workspace_id == workspace_id)
            .order_by(AgentRun.updated_at.desc())
            .limit(15),
        )
    ).all()
    for run in runs:
        inp = run.input_json or {}
        if inp.get("practice_kind") != "mock_interview":
            continue
        sessions[str(run.id)] = {
            "session_id": str(run.id),
            "opportunity_title": inp.get("opportunity_title"),
            "weak_spots": [],
            "run_status": run.status,
            "last_recorded_at": run.updated_at.isoformat() if run.updated_at else None,
        }

    mock_sessions = sorted(
        sessions.values(),
        key=lambda row: row.get("last_recorded_at") or "",
        reverse=True,
    )

    return {
        "question_sets": question_sets,
        "mock_sessions": mock_sessions,
        "scope_note": "Practice data from your workspace runs and study briefs only.",
    }
