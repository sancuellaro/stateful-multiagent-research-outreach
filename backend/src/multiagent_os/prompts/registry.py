"""Versioned on-disk prompts (DB override later via prompt_versions)."""

from __future__ import annotations

from importlib import resources

_PACKAGE = "multiagent_os.prompts.files"


def get(prompt_name: str, *, version: str = "v1") -> tuple[str, str]:
    """Return (text, version_label) for a named prompt."""
    resource_name = f"{prompt_name}/{version}.txt"
    try:
        path = resources.files(_PACKAGE).joinpath(resource_name)
        text = path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError) as exc:
        msg = f"Prompt {prompt_name!r} version {version!r} not found"
        raise KeyError(msg) from exc
    return text, version
