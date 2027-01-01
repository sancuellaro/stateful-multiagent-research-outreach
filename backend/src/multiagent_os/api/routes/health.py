"""Liveness and readiness HTTP routes."""

from __future__ import annotations

import json

from fastapi import APIRouter, Response, status

from multiagent_os.auth.dependencies import DbSession
from multiagent_os.core.readiness import gather_readiness

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(session: DbSession) -> Response:
    report = await gather_readiness(session)
    body = {"status": "ready" if report.ready else "not_ready", "checks": report.as_dict()}
    code = status.HTTP_200_OK if report.ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return Response(content=json.dumps(body), status_code=code, media_type="application/json")
