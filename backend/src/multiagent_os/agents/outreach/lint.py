"""Deterministic outreach draft lint (length, banned phrases, claims, follow-up novelty)."""

from __future__ import annotations

import re
import uuid

from multiagent_os.agents.outreach.schemas import (
    OutreachChannel,
    OutreachClaim,
    OutreachDraftPayload,
    OutreachLanguage,
)
from multiagent_os.claims.deterministic import layer1_verify_claim_text
from multiagent_os.cv.schema import Claim, EvidenceCatalog

_BANNED_EN = (
    "i hope this email finds you well",
    "i am writing to express",
    "passionate",
    "synergy",
    "leverage",
)
_BANNED_ES = (
    "me dirijo a usted con el fin de",
    "sin más a que hacer referencia",
)

_LINKEDIN_MAX = 300


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def channel_max_chars(channel: OutreachChannel) -> int | None:
    if channel == "linkedin_note":
        return _LINKEDIN_MAX
    if channel == "dm":
        return 2000
    return None


def find_banned_phrases(body: str, *, language: OutreachLanguage) -> list[str]:
    hay = _normalize(body)
    hits: list[str] = []
    for phrase in _BANNED_EN:
        if phrase in hay:
            hits.append(phrase)
    if language == "es":
        for phrase in _BANNED_ES:
            if phrase in hay:
                hits.append(phrase)
    return hits


def validate_claim_backing(
    claims: list[OutreachClaim],
    *,
    verified_evidence: set[uuid.UUID],
    company_urls: set[str],
) -> tuple[list[OutreachClaim], list[str]]:
    errors: list[str] = []
    cleaned: list[OutreachClaim] = []
    for claim in claims:
        if claim.evidence_id is not None:
            if claim.evidence_id not in verified_evidence:
                errors.append(f"evidence_not_verified:{claim.evidence_id}")
                continue
        elif claim.company_source_url:
            url = claim.company_source_url.rstrip("/")
            allowed = {u.rstrip("/") for u in company_urls}
            if url not in allowed:
                errors.append(f"company_source_url not in brief: {url}")
                continue
        cleaned.append(claim)
    return cleaned, errors


def _verify_claims_with_catalog(
    claims: list[OutreachClaim],
    *,
    catalog: EvidenceCatalog,
    workspace_id: uuid.UUID,
) -> list[str]:
    errors: list[str] = []
    for idx, outreach_claim in enumerate(claims):
        if outreach_claim.evidence_id is None:
            continue
        claim = Claim(
            id=f"outreach-{idx}",
            text=outreach_claim.text,
            evidence_ids=[outreach_claim.evidence_id],
        )
        errors.extend(
            layer1_verify_claim_text(
                outreach_claim.text,
                claim=claim,
                catalog=catalog,
                workspace_id=workspace_id,
            ),
        )
    return errors


def lint_draft(
    payload: OutreachDraftPayload,
    *,
    channel: OutreachChannel,
    language: OutreachLanguage,
    verified_evidence: set[uuid.UUID],
    company_urls: set[str],
    prior_bodies: list[str],
    evidence_catalog: EvidenceCatalog | None = None,
    workspace_id: uuid.UUID | None = None,
) -> tuple[OutreachDraftPayload | None, list[str]]:
    errors: list[str] = []
    banned = find_banned_phrases(payload.body, language=language)
    if banned:
        errors.append(f"banned phrases: {', '.join(banned)}")
    limit = channel_max_chars(channel)
    if limit is not None and len(payload.body) > limit:
        errors.append(f"body length {len(payload.body)} exceeds {limit} for {channel}")
    if channel == "email" and not (payload.subject and payload.subject.strip()):
        errors.append("email channel requires subject")

    cleaned_claims, claim_errors = validate_claim_backing(
        payload.claims,
        verified_evidence=verified_evidence,
        company_urls=company_urls,
    )
    errors.extend(claim_errors)
    cited = [claim for claim in payload.claims if claim.evidence_id is not None]
    if cited and (evidence_catalog is None or workspace_id is None):
        errors.append("evidence catalog required")
    elif evidence_catalog is not None and workspace_id is not None:
        errors.extend(
            _verify_claims_with_catalog(
                cleaned_claims,
                catalog=evidence_catalog,
                workspace_id=workspace_id,
            ),
        )
    if not cleaned_claims:
        errors.append("no claims remained after backing check")

    if prior_bodies and not follow_up_adds_new(payload.body, prior_bodies):
        errors.append("follow-up must add new content vs prior drafts")

    if errors:
        return None, errors
    return payload.model_copy(update={"claims": cleaned_claims}), []


def follow_up_adds_new(body: str, prior_bodies: list[str]) -> bool:
    current = _normalize(body)
    for prior in prior_bodies:
        if current == _normalize(prior):
            return False
        prior_sents = {_normalize(s) for s in re.split(r"[.!?]+", prior) if s.strip()}
        new_sents = {_normalize(s) for s in re.split(r"[.!?]+", body) if s.strip()}
        if not (new_sents - prior_sents):
            return False
    return True
