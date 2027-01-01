"""Anti-hallucination CV claim verifier (layer 1 deterministic + optional layer 2 judge).

Does not eliminate all hallucinations; layer 1 is fail-closed on structural grounds.
"""

from __future__ import annotations

import re
import uuid
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from multiagent_os.cv.catalog_render import (
    render_end_date,
    render_organization,
    render_role_title,
    render_start_date,
)
from multiagent_os.cv.schema import (
    Claim,
    CVDocument,
    EvidenceCatalog,
    ExperienceEntry,
)
from multiagent_os.cv.skill_aliases import find_skill_terms_in_text

EntailmentVerdict = Literal["supported", "overstated", "unsupported"]
ClaimStatus = Literal["pass", "blocked"]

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


class Layer2Result(BaseModel):
    verdict: EntailmentVerdict
    reason: str = Field(max_length=500)


class ClaimVerificationResult(BaseModel):
    claim_id: str
    status: ClaimStatus
    layer1_issues: list[str] = Field(default_factory=list)
    layer2: Layer2Result | None = None
    remediated_text: str | None = None


class VerificationReport(BaseModel):
    """Per-claim outcomes; artifact_verified requires layer 2 judge to have run successfully."""

    claim_results: list[ClaimVerificationResult]
    artifact_verified: bool = False
    judge_available: bool = False

    @property
    def all_pass(self) -> bool:
        return all(r.status == "pass" for r in self.claim_results)

    def blocked_claim_ids(self) -> list[str]:
        return [r.claim_id for r in self.claim_results if r.status == "blocked"]


class CvVerifierJudge(Protocol):
    async def judge_claim(self, *, claim_text: str, evidence_excerpt: str) -> Layer2Result | None:
        """Return None when the judge is unavailable (fail closed for artifact_verified)."""


class UnavailableCvVerifierJudge:
    async def judge_claim(self, *, claim_text: str, evidence_excerpt: str) -> Layer2Result | None:
        _ = claim_text, evidence_excerpt
        return None


def _corpus_for_evidence(catalog: EvidenceCatalog, evidence_ids: list[uuid.UUID]) -> str:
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

    corpus = _corpus_for_evidence(catalog, list(claim.evidence_ids))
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


def layer1_verify_experience_entry(
    entry: ExperienceEntry,
    *,
    catalog: EvidenceCatalog,
    workspace_id: uuid.UUID,
) -> list[str]:
    issues: list[str] = []
    title_row = catalog.get(entry.role_title.evidence_id)
    org_row = catalog.get(entry.organization.evidence_id)
    ref_pairs = (
        (title_row, entry.role_title.evidence_id),
        (org_row, entry.organization.evidence_id),
    )
    for row, eid in ref_pairs:
        if row is None:
            issues.append(f"evidence_missing:{eid}")
        elif row.workspace_id != workspace_id:
            issues.append(f"evidence_wrong_workspace:{eid}")
        elif not row.is_verified:
            issues.append(f"evidence_not_verified:{eid}")

    if title_row and render_role_title(entry.role_title, catalog) != title_row.title:
        issues.append("role_title_mismatch")
    if org_row and render_organization(entry.organization, catalog) != org_row.organization:
        issues.append("organization_mismatch")

    start = render_start_date(entry.start_date, catalog)
    start_row = catalog.get(entry.start_date.evidence_id)
    if start_row and start is not None and start_row.start_date != start:
        issues.append("start_date_mismatch")
    if entry.end_date:
        end = render_end_date(entry.end_date, catalog)
        end_row = catalog.get(entry.end_date.evidence_id)
        if end_row and end is not None and end_row.end_date != end:
            issues.append("end_date_mismatch")
    return issues


async def verify_claim(
    claim: Claim,
    *,
    claim_text: str,
    catalog: EvidenceCatalog,
    workspace_id: uuid.UUID,
    judge: CvVerifierJudge | None = None,
    jd_keywords: list[str] | None = None,
) -> ClaimVerificationResult:
    layer1 = layer1_verify_claim_text(
        claim_text,
        claim=claim,
        catalog=catalog,
        workspace_id=workspace_id,
        jd_keywords=jd_keywords,
    )
    result = ClaimVerificationResult(claim_id=claim.id, status="pass", layer1_issues=layer1)
    if layer1:
        result.status = "blocked"
        return result

    if judge is None:
        judge = UnavailableCvVerifierJudge()
    excerpt = _corpus_for_evidence(catalog, list(claim.evidence_ids))
    layer2 = await judge.judge_claim(claim_text=claim_text, evidence_excerpt=excerpt)
    if layer2 is None:
        result.status = "pass"
        return result
    result.layer2 = layer2
    if layer2.verdict != "supported":
        result.status = "blocked"
    return result


def iter_document_claims(doc: CVDocument) -> list[tuple[Claim, str]]:
    pairs: list[tuple[Claim, str]] = []
    if doc.headline:
        pairs.append((doc.headline, doc.headline.text))
    for claim in doc.summary_sentences:
        pairs.append((claim, claim.text))
    for group in doc.skills_groups:
        for claim in group.items:
            pairs.append((claim, claim.text))
    for experience in doc.experience:
        for claim in experience.bullets:
            pairs.append((claim, claim.text))
    for project in doc.projects:
        for claim in project.bullets:
            pairs.append((claim, claim.text))
    for education in doc.education:
        for claim in education.bullets:
            pairs.append((claim, claim.text))
    for language in doc.languages:
        pairs.append((language.label, language.label.text))
    return pairs


async def verify_cv_document(
    doc: CVDocument,
    *,
    catalog: EvidenceCatalog,
    workspace_id: uuid.UUID,
    judge: CvVerifierJudge | None = None,
    jd_keywords: list[str] | None = None,
    claim_text_overrides: dict[str, str] | None = None,
) -> VerificationReport:
    judge_used = judge is not None
    effective_judge = judge
    overrides = claim_text_overrides or {}
    results: list[ClaimVerificationResult] = []
    judge_ran = False

    for entry in doc.experience:
        structural = layer1_verify_experience_entry(
            entry,
            catalog=catalog,
            workspace_id=workspace_id,
        )
        if structural:
            synthetic = Claim(
                id=f"experience:{entry.role_title.evidence_id}",
                text="(structural)",
                evidence_ids=[entry.role_title.evidence_id],
            )
            results.append(
                ClaimVerificationResult(
                    claim_id=synthetic.id,
                    status="blocked",
                    layer1_issues=structural,
                ),
            )

    for claim, default_text in iter_document_claims(doc):
        text = overrides.get(claim.id, default_text)
        row = await verify_claim(
            claim,
            claim_text=text,
            catalog=catalog,
            workspace_id=workspace_id,
            judge=effective_judge,
            jd_keywords=jd_keywords,
        )
        if row.layer2 is not None:
            judge_ran = True
        results.append(row)

    artifact_verified = judge_ran and all(r.status == "pass" for r in results)
    return VerificationReport(
        claim_results=results,
        artifact_verified=artifact_verified,
        judge_available=judge_used and judge_ran,
    )


def evidence_fallback_wording(
    claim: Claim,
    catalog: EvidenceCatalog,
) -> str | None:
    for eid in claim.evidence_ids:
        row = catalog.get(eid)
        if row and row.summary and row.summary.strip():
            return row.summary.strip()
    for eid in claim.evidence_ids:
        row = catalog.get(eid)
        if row and row.title:
            return row.title.strip()
    return None


def remediate_cv_document(
    doc: CVDocument,
    *,
    catalog: EvidenceCatalog,
    blocked_claim_ids: set[str],
    original_claim_text: dict[str, str],
) -> tuple[CVDocument, dict[str, str]]:
    """Revert blocked claims to evidence wording or drop when no safe fallback exists."""
    overrides: dict[str, str] = {}
    for claim, _text in iter_document_claims(doc):
        if claim.id not in blocked_claim_ids:
            continue
        fallback = evidence_fallback_wording(claim, catalog)
        if fallback is None:
            fallback = original_claim_text.get(claim.id)
        if fallback is None:
            overrides[claim.id] = ""
        else:
            overrides[claim.id] = fallback

    def apply_claim(c: Claim) -> Claim | None:
        if c.id not in overrides:
            return c
        new_text = overrides[c.id].strip()
        if not new_text:
            return None
        return c.model_copy(update={"text": new_text})

    headline = doc.headline
    if headline and headline.id in overrides:
        headline = apply_claim(headline)

    summary: list[Claim] = []
    for c in doc.summary_sentences:
        applied = apply_claim(c)
        if applied is not None:
            summary.append(applied)

    skills_groups = []
    for group in doc.skills_groups:
        items = [c for c in (apply_claim(it) for it in group.items) if c is not None]
        if items:
            skills_groups.append(group.model_copy(update={"items": items}))

    experience: list[ExperienceEntry] = []
    for experience_row in doc.experience:
        bullets = [c for c in (apply_claim(b) for b in experience_row.bullets) if c is not None]
        experience.append(experience_row.model_copy(update={"bullets": bullets}))

    projects = []
    for project_row in doc.projects:
        bullets = [c for c in (apply_claim(b) for b in project_row.bullets) if c is not None]
        projects.append(project_row.model_copy(update={"bullets": bullets}))

    education = []
    for education_row in doc.education:
        bullets = [c for c in (apply_claim(b) for b in education_row.bullets) if c is not None]
        education.append(education_row.model_copy(update={"bullets": bullets}))

    languages = []
    for language_row in doc.languages:
        applied = apply_claim(language_row.label)
        if applied is not None:
            languages.append(language_row.model_copy(update={"label": applied}))

    updated = doc.model_copy(
        update={
            "headline": headline,
            "summary_sentences": summary,
            "skills_groups": skills_groups,
            "experience": experience,
            "projects": projects,
            "education": education,
            "languages": languages,
        },
    )
    return updated, overrides


async def verify_outreach_claim_sentence(
    *,
    claim_id: str,
    text: str,
    evidence_id: uuid.UUID | None,
    catalog: EvidenceCatalog | None,
    workspace_id: uuid.UUID,
    judge: CvVerifierJudge | None = None,
) -> ClaimVerificationResult:
    if evidence_id is None or catalog is None:
        return ClaimVerificationResult(claim_id=claim_id, status="pass")
    row = catalog.get(evidence_id)
    if row is None:
        return ClaimVerificationResult(
            claim_id=claim_id,
            status="blocked",
            layer1_issues=[f"evidence_missing:{evidence_id}"],
        )
    claim = Claim(id=claim_id, text=text, evidence_ids=[evidence_id])
    return await verify_claim(
        claim,
        claim_text=text,
        catalog=catalog,
        workspace_id=workspace_id,
        judge=judge,
    )


def format_report_for_user(report: VerificationReport) -> str:
    lines: list[str] = []
    for row in report.claim_results:
        if row.status == "pass":
            continue
        detail = ", ".join(row.layer1_issues)
        if row.layer2 is not None:
            detail = f"{detail}; entailment={row.layer2.verdict}: {row.layer2.reason}".strip("; ")
        lines.append(f"{row.claim_id}: {detail or 'blocked'}")
    if not report.artifact_verified:
        lines.append("artifact_verified=false (judge unavailable or claims blocked)")
    return "\n".join(lines)


__all__ = [
    "ClaimVerificationResult",
    "ClaimStatus",
    "CvVerifierJudge",
    "EntailmentVerdict",
    "Layer2Result",
    "UnavailableCvVerifierJudge",
    "evidence_fallback_wording",
    "format_report_for_user",
    "layer1_verify_claim_text",
    "remediate_cv_document",
    "verify_claim",
    "verify_cv_document",
    "verify_outreach_claim_sentence",
    "VerificationReport",
]
