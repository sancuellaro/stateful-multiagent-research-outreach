"""Sanitized checkpoint snapshots for HTTP clients."""

from __future__ import annotations

from typing import Any


def _preview_subject(subject: Any) -> str | None:
    if not isinstance(subject, str):
        return None
    text = subject.strip()
    if not text:
        return None
    return text[:80] + ("…" if len(text) > 80 else "")


def sanitize_run_state(state: dict[str, Any]) -> dict[str, Any]:
    """Drop prompts, secrets, raw JD/CV text, and full outreach bodies."""
    artifact = state.get("outreach_approval_artifact")
    safe_artifact: dict[str, Any] | None = None
    if isinstance(artifact, dict):
        body = artifact.get("body")
        body_len = len(str(body)) if body is not None else 0
        safe_artifact = {
            "channel": artifact.get("channel"),
            "language": artifact.get("language"),
            "recipient_type": artifact.get("recipient_type"),
            "subject_preview": _preview_subject(artifact.get("subject")),
            "body_length": body_len,
        }

    company_brief = state.get("company_brief")
    safe_brief: dict[str, Any] | None = None
    if isinstance(company_brief, dict) and company_brief.get("company_name"):
        safe_brief = {
            "company_name": str(company_brief.get("company_name", ""))[:255],
            "source_urls": [
                str(u)[:2048]
                for u in (company_brief.get("source_urls") or [])
                if isinstance(u, str)
            ][:32],
            "product": company_brief.get("product"),
            "customers": company_brief.get("customers") or [],
            "tech_stack_signals": company_brief.get("tech_stack_signals") or [],
            "stage": company_brief.get("stage"),
            "hiring_signals": company_brief.get("hiring_signals") or [],
            "likely_pain_points": company_brief.get("likely_pain_points") or [],
            "talking_points": company_brief.get("talking_points") or [],
            "fetched_at": company_brief.get("fetched_at"),
        }

    matrix = state.get("role_fit_matrix")
    safe_matrix = matrix if isinstance(matrix, list) else None

    return {
        "research_complete": bool(state.get("research_complete")),
        "fit_complete": bool(state.get("fit_complete")),
        "outreach_complete": bool(state.get("outreach_complete")),
        "approval_complete": bool(state.get("approval_complete")),
        "export_unlocked": bool(state.get("export_unlocked")),
        "research_summary": state.get("research_summary"),
        "fit_summary": state.get("fit_summary"),
        "outreach_summary": state.get("outreach_summary"),
        "role_fit_score": state.get("role_fit_score"),
        "run_status": state.get("run_status"),
        "run_failure_code": state.get("run_failure_code"),
        "approval_id": state.get("approval_id"),
        "approval_artifact_version": state.get("approval_artifact_version"),
        "approval_content_sha256": state.get("approval_content_sha256"),
        "outreach_approval_version": state.get("outreach_approval_version"),
        "outreach_approval_artifact": safe_artifact,
        "waiting_interrupt": bool(state.get("__interrupt__")),
        "company_brief": safe_brief,
        "role_fit_matrix": safe_matrix,
    }
