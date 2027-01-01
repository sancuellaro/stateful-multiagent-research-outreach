"""Per-request logging context (contextvars)."""

from __future__ import annotations

import contextvars
import uuid
from dataclasses import dataclass

_request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id",
    default=None,
)
_workspace_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "workspace_id",
    default=None,
)
_user_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "user_id",
    default=None,
)
_run_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "run_id",
    default=None,
)


@dataclass(frozen=True)
class RequestContextState:
    request_id: str
    workspace_id: str | None = None
    user_id: str | None = None
    run_id: str | None = None


def new_request_id() -> str:
    return str(uuid.uuid4())


def set_request_id(request_id: str) -> None:
    _request_id_var.set(request_id)


def get_request_id() -> str | None:
    return _request_id_var.get()


def bind_run_id(run_id: str | None) -> None:
    if run_id:
        _run_id_var.set(run_id)


def bind_identity(
    *,
    user_id: str | None = None,
    workspace_id: str | None = None,
    run_id: str | None = None,
) -> None:
    if user_id is not None:
        _user_id_var.set(user_id)
    if workspace_id is not None:
        _workspace_id_var.set(workspace_id)
    if run_id is not None:
        _run_id_var.set(run_id)


def clear_context() -> None:
    for var in (_request_id_var, _workspace_id_var, _user_id_var, _run_id_var):
        var.set(None)


def context_for_logging() -> dict[str, str]:
    out: dict[str, str] = {}
    if (rid := get_request_id()) is not None:
        out["request_id"] = rid
    if (wid := _workspace_id_var.get()) is not None:
        out["workspace_id"] = wid
    if (uid := _user_id_var.get()) is not None:
        out["user_id"] = uid
    if (run := _run_id_var.get()) is not None:
        out["run_id"] = run
    return out
