"""Approval queue helpers."""

from __future__ import annotations

from multiagent_os.agents.approval.queue import _cv_plaintext


def test_cv_plaintext_joins_claims() -> None:
    doc = {"claims": [{"text": "Built APIs"}, {"text": "Led team"}]}
    text = _cv_plaintext(doc)
    assert "Built APIs" in text
    assert "Led team" in text
