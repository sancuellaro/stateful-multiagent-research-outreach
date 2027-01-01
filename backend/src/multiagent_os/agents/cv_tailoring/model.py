"""Per-claim rephrase model (never whole-CV prompts)."""

from __future__ import annotations

from typing import Protocol

from multiagent_os.cv.schema import Claim


class CvTailoringModel(Protocol):
    def rephrase_claim(
        self,
        *,
        claim: Claim,
        evidence_excerpt: str,
        jd_terms_allowed: list[str],
        verifier_feedback: str | None = None,
    ) -> str: ...


class MockCvTailoringModel:
    """Deterministic mock for tests; can inject a forbidden JD term once."""

    def __init__(self, *, inject_jd_term: str | None = None) -> None:
        self._inject = inject_jd_term
        self._inject_used = False

    def rephrase_claim(
        self,
        *,
        claim: Claim,
        evidence_excerpt: str,
        jd_terms_allowed: list[str],
        verifier_feedback: str | None = None,
    ) -> str:
        _ = jd_terms_allowed
        if verifier_feedback and "jd_term_without_evidence" in verifier_feedback:
            return claim.text
        text = claim.text.strip()
        if self._inject and not self._inject_used:
            self._inject_used = True
            return f"{text} and {self._inject} production experience"
        if len(text) > 40:
            return text[: len(text) - 8].rstrip() + "."
        return text


class DefaultCvTailoringModel:
    """Placeholder: returns claim unchanged until a live LLM adapter is wired."""

    def rephrase_claim(
        self,
        *,
        claim: Claim,
        evidence_excerpt: str,
        jd_terms_allowed: list[str],
        verifier_feedback: str | None = None,
    ) -> str:
        _ = evidence_excerpt, jd_terms_allowed, verifier_feedback
        return claim.text
