"""Validate JD structured extractions against untrusted source text."""

from __future__ import annotations

from multiagent_os.knowledge.role_adaptation_schemas import (
    JobRequirements,
    JobRequirementsDraft,
    QuotedItem,
)
from multiagent_os.knowledge.validation import quote_found_in_document


class InvalidJobDescriptionError(ValueError):
    """Raised when quotes are not grounded in the JD body."""


def _validate_quote(label: str, quote: str, jd_text: str) -> None:
    if not quote_found_in_document(quote, jd_text):
        msg = f"source_quote for {label!r} not found in job description"
        raise InvalidJobDescriptionError(msg)


def _validate_items(items: list[QuotedItem], jd_text: str) -> None:
    for item in items:
        _validate_quote(item.label, item.source_quote, jd_text)


def validate_job_requirements(draft: JobRequirementsDraft, jd_text: str) -> JobRequirements:
    if not quote_found_in_document(draft.title, jd_text):
        msg = "title not found in job description"
        raise InvalidJobDescriptionError(msg)
    if draft.seniority_asked and not quote_found_in_document(draft.seniority_asked, jd_text):
        msg = "seniority_asked not found in job description"
        raise InvalidJobDescriptionError(msg)
    _validate_items(draft.must_have, jd_text)
    _validate_items(draft.nice_to_have, jd_text)
    _validate_items(draft.responsibilities, jd_text)
    _validate_items(draft.location_timezone_rules, jd_text)
    if draft.work_authorization is not None:
        _validate_quote(
            draft.work_authorization.label,
            draft.work_authorization.source_quote,
            jd_text,
        )
    if draft.onsite_requirement is not None:
        _validate_quote(
            draft.onsite_requirement.label,
            draft.onsite_requirement.source_quote,
            jd_text,
        )
    if draft.salary is not None:
        _validate_quote(draft.salary.stated_text, draft.salary.source_quote, jd_text)
    return JobRequirements.model_validate(draft.model_dump())
