"""Who may download draft vs final CV exports."""

from __future__ import annotations

from multiagent_os.core.exceptions import ForbiddenError


def final_export_allowed(
    *,
    export_unlocked: bool,
    artifact_verified: bool,
    human_approved: bool,
) -> bool:
    return bool(export_unlocked and artifact_verified and human_approved)


def assert_download_allowed(
    *,
    final: bool,
    export_unlocked: bool,
    artifact_verified: bool,
    human_approved: bool,
) -> None:
    if not final:
        return
    if not final_export_allowed(
        export_unlocked=export_unlocked,
        artifact_verified=artifact_verified,
        human_approved=human_approved,
    ):
        raise ForbiddenError(
            "Final CV download requires verifier pass, human approval, and export unlock",
        )
