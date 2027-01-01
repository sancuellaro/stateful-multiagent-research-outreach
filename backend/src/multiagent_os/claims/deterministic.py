"""Shared deterministic claim checks for CV verification and outreach grounding."""

from __future__ import annotations

import re
import uuid

from multiagent_os.cv.schema import Claim, EvidenceCatalog
from multiagent_os.cv.skill_aliases import find_skill_terms_in_text

_BANNED_SENIORITY = re.compile(
    r"\b(senior|lead|principal|staff|expert|architect|director|vp|chief)\b",
    re.I,
)
_BANNED_SUPERLATIVE = re.compile(
    r"\b(best|world[- ]class|unparalleled|top[- ]tier|guru|ninja|rockstar)\b",
    re.I,
)
_PERCENT = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*%")
_MONEY = re.compile(
    r"(?:[$€£]\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*(?:usd|eur|million|m\b|k\b|mil))",
    re.I,
)
_PLAIN_NUMBER = re.compile(r"\b\d{2,}(?:[.,]\d+)?\b")
_DATE_ISO = re.compile(r"\b(20\d{2}|19\d{2})[-/](0?[1-9]|1[0-2])(?:[-/](0?[1-9]|[12]\d|3[01]))?\b")
_DATE_YEAR = re.compile(r"\b(20\d{2}|19\d{2})\b")
_STRONG_VERBS = frozenset(
    {
        "led",
        "built",
        "architected",
        "designed",
        "owned",
        "spearheaded",
        "lideré",
        "lidere",
        "construí",
        "construi",
    },
)
_WEAK_EVIDENCE_MARKERS = frozenset(
    {
        "used",
        "participated",
        "assisted",
        "supported",
        "helped",
        "participé",
        "participe",
        "participo",
        "ayudé",
        "ayude",
        "apoyé",
        "apoye",
    },
)


def corpus_for_evidence(catalog: EvidenceCatalog, evidence_ids: list[uuid.UUID]) -> str:
    parts: list[str] = []
    for eid in evidence_ids:
        row = catalog.get(eid)
        if row is None:
            continue
        parts.extend(
            [
                row.title,
                row.organization,
                str(row.start_date or ""),
                str(row.end_date or ""),
                row.summary or "",
            ],
        )
    return " ".join(parts)


def _normalize_number_token(raw: str) -> set[str]:
    compact = raw.replace(",", "").replace(" ", "").lower()
    variants = {compact, raw.lower()}
    if "." in compact:
        variants.add(compact.replace(".", ","))
    return variants


def _numbers_in_claim(text: str) -> list[str]:
    found: list[str] = []
    for match in _PERCENT.finditer(text):
        found.append(match.group(1))
        found.append(f"{match.group(1)}%")
    for match in _MONEY.finditer(text):
        found.append(match.group(0))
    for match in _PLAIN_NUMBER.finditer(text):
        found.append(match.group(0))
    return found


def _corpus_contains_money(corpus_l: str, money_token: str) -> bool:
    return money_token.lower() in corpus_l


def _dates_in_claim(text: str) -> list[str]:
    found: list[str] = []
    for match in _DATE_ISO.finditer(text):
        found.append(match.group(0))
    for match in _DATE_YEAR.finditer(text):
        found.append(match.group(1))
    return found


def _corpus_contains_number(corpus: str, token: str) -> bool:
    corpus_l = corpus.lower()
    for variant in _normalize_number_token(token):
        if re.search(rf"(?<!\d){re.escape(variant)}(?!\d)", corpus_l):
            return True
    return False


def layer1_verify_evidence_ids(
    claim: Claim,
    *,
    catalog: EvidenceCatalog,
    workspace_id: uuid.UUID,
) -> list[str]:
    issues: list[str] = []
    for eid in claim.evidence_ids:
        row = catalog.get(eid)
        if row is None:
            issues.append(f"evidence_missing:{eid}")
            continue
        if row.workspace_id != workspace_id:
            issues.append(f"evidence_wrong_workspace:{eid}")
        if not row.is_verified:
            issues.append(f"evidence_not_verified:{eid}")
    return issues


def layer1_verify_claim_text(
    text: str,
    *,
    claim: Claim,
    catalog: EvidenceCatalog,
    workspace_id: uuid.UUID,
    jd_keywords: list[str] | None = None,
) -> list[str]:
    issues = layer1_verify_evidence_ids(claim, catalog=catalog, workspace_id=workspace_id)
    if issues:
        return issues

    corpus = corpus_for_evidence(catalog, list(claim.evidence_ids))
    corpus_l = corpus.lower()
    lowered = text.lower()

    for kw in jd_keywords or []:
        term = kw.strip().lower()
        if len(term) < 3:
            continue
        if term in lowered and term not in corpus_l:
            issues.append(f"jd_term_without_evidence:{term}")

    for match in _BANNED_SENIORITY.finditer(text):
        term = match.group(0).lower()
        if term not in corpus_l:
            issues.append(f"seniority_without_evidence:{term}")

    for match in _BANNED_SUPERLATIVE.finditer(text):
        issues.append(f"superlative_banned:{match.group(0).lower()}")

    for money_match in _MONEY.finditer(text):
        token = money_match.group(0)
        if not _corpus_contains_money(corpus_l, token):
            issues.append(f"number_without_evidence:{token}")
    for match in _PERCENT.finditer(text):
        pct = f"{match.group(1)}%"
        if not _corpus_contains_number(corpus, match.group(1)) and pct.lower() not in corpus_l:
            issues.append(f"number_without_evidence:{pct}")
    for match in _PLAIN_NUMBER.finditer(text):
        num = match.group(0)
        if not _corpus_contains_number(corpus, num):
            issues.append(f"number_without_evidence:{num}")

    for dt in _dates_in_claim(text):
        if dt not in corpus and dt not in corpus_l:
            issues.append(f"date_without_evidence:{dt}")

    for skill in find_skill_terms_in_text(text):
        if skill not in find_skill_terms_in_text(corpus) and skill not in corpus_l:
            issues.append(f"technology_without_evidence:{skill}")

    claim_verbs = {w.strip(".,;:") for w in re.split(r"\s+", lowered) if w.strip(".,;:")}
    evidence_verbs = {w.strip(".,;:") for w in re.split(r"\s+", corpus_l) if w.strip(".,;:")}
    if (
        claim_verbs & _STRONG_VERBS
        and not (evidence_verbs & _STRONG_VERBS)
        and evidence_verbs & _WEAK_EVIDENCE_MARKERS
    ):
        issues.append("strong_verb_without_evidence")

    return issues
