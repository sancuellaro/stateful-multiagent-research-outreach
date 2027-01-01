"""Scaffold smoke tests (no network, no LLM)."""

from multiagent_os import __version__


def test_package_version_is_semver_stub() -> None:
    assert __version__.startswith("0.")
