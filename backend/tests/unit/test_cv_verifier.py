"""CV verifier: layer 1 adversarial table + layer 2 non-override."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

import pytest

from multiagent_os.cv.schema import Claim, EvidenceCatalog, EvidenceRecord
from multiagent_os.cv.verifier import layer1_verify_claim_text, verify_claim
from multiagent_os.cv.verifier_judge import MockCvVerifierJudge

_WS = uuid.uuid4()
_E = uuid.uuid4()


@dataclass(frozen=True)
class AdversarialCase:
    name: str
    evidence: str
    claim: str
    blocked: bool
    issue_prefix: str | None = None
    language: str = "en"


def _record(summary: str) -> EvidenceRecord:
    return EvidenceRecord(
        id=_E,
        workspace_id=_WS,
        status="verified",
        title="Engineer",
        organization="Acme",
        start_date=date(2020, 1, 1),
        end_date=date(2023, 1, 1),
        summary=summary,
    )


def _catalog(summary: str) -> EvidenceCatalog:
    return EvidenceCatalog.from_records([_record(summary)], workspace_id=_WS)


def _claim(text: str) -> Claim:
    return Claim(id="c0", text=text, evidence_ids=[_E])


# ruff: noqa: E501
ADVERSARIAL_CASES: tuple[AdversarialCase, ...] = (
    AdversarialCase(
        "invented_metric",
        "Built APIs for billing.",
        "Improved latency by 40%.",
        True,
        "number_without_evidence",
    ),
    AdversarialCase(
        "metric_in_evidence",
        "Cut latency by 40% in staging.",
        "Cut latency by 40% in staging.",
        False,
    ),
    AdversarialCase(
        "extra_technology",
        "Python services only.",
        "Python and Kubernetes in production.",
        True,
        "technology_without_evidence",
    ),
    AdversarialCase(
        "tech_alias", "Used postgres for storage.", "Comfortable with PostgreSQL.", False
    ),
    AdversarialCase("k8s_alias", "Ran services on k8s.", "Experience with kubernetes.", False),
    AdversarialCase(
        "led_vs_participated",
        "Participated in roadmap planning.",
        "Led roadmap planning for the team.",
        True,
        "strong_verb_without_evidence",
    ),
    AdversarialCase(
        "built_vs_used",
        "Used internal CI templates.",
        "Built the CI platform.",
        True,
        "strong_verb_without_evidence",
    ),
    AdversarialCase("used_matches", "Used Django for APIs.", "Used Django for APIs.", False),
    AdversarialCase(
        "senior_title_es_en",
        "Backend engineer.",
        "Senior backend engineer delivery.",
        True,
        "seniority_without_evidence",
    ),
    AdversarialCase(
        "senior_in_source",
        "Senior backend engineer at Acme.",
        "Senior backend engineer at Acme.",
        False,
    ),
    AdversarialCase(
        "superlative", "Shipped features.", "World-class engineer.", True, "superlative_banned"
    ),
    AdversarialCase(
        "money_invented",
        "Handled invoices.",
        "Managed $2M budget.",
        True,
        "number_without_evidence",
    ),
    AdversarialCase(
        "money_es_format", "Proyecto de 5.000 EUR.", "Proyecto de 5.000 EUR aprobado.", False
    ),
    AdversarialCase("percent_comma", "Subió tráfico 12,5%.", "Subió tráfico 12,5%.", False),
    AdversarialCase("year_in_claim", "Joined in 2019.", "Joined in 2019.", False),
    AdversarialCase(
        "year_invented", "Joined recently.", "Joined in 2019.", True, "date_without_evidence"
    ),
    AdversarialCase(
        "date_iso", "Work from 2020-01 to 2020-06.", "Work from 2020-01 to 2020-06.", False
    ),
    AdversarialCase(
        "jd_term_stray",
        "Python tooling.",
        "Python tooling with rust nightly.",
        True,
        "technology_without_evidence",
    ),
    AdversarialCase(
        "expert_banned",
        "Wrote docs.",
        "Domain expert on payments.",
        True,
        "seniority_without_evidence",
    ),
    AdversarialCase(
        "tensorflow_extra",
        "ML scoring with sklearn.",
        "Production tensorflow models.",
        True,
        "technology_without_evidence",
    ),
    AdversarialCase(
        "plain_number",
        "Team of engineers.",
        "Managed team of 12 engineers.",
        True,
        "number_without_evidence",
    ),
    AdversarialCase(
        "number_in_evidence", "Team of 12 engineers.", "Managed team of 12 engineers.", False
    ),
    AdversarialCase(
        "es_participé", "Participé en diseño de APIs.", "Participé en diseño de APIs.", False
    ),
    AdversarialCase(
        "es_lideré",
        "Participé en diseño de APIs.",
        "Lideré el diseño de APIs.",
        True,
        "strong_verb_without_evidence",
    ),
    AdversarialCase(
        "react_ok",
        "Frontend en React.",
        "Frontend en React y TypeScript.",
        True,
        "technology_without_evidence",
    ),
)


@pytest.mark.parametrize("case", ADVERSARIAL_CASES, ids=[c.name for c in ADVERSARIAL_CASES])
def test_layer1_adversarial_table(case: AdversarialCase) -> None:
    catalog = _catalog(case.evidence)
    issues = layer1_verify_claim_text(
        case.claim,
        claim=_claim(case.claim),
        catalog=catalog,
        workspace_id=_WS,
    )
    if case.blocked:
        assert issues, case.name
        if case.issue_prefix:
            assert any(i.startswith(case.issue_prefix) for i in issues), issues
    else:
        assert not issues, issues


@pytest.mark.asyncio
async def test_layer2_never_overrides_layer1() -> None:
    catalog = _catalog("Python only.")
    claim = _claim("Python and kubernetes everywhere.")
    judge = MockCvVerifierJudge(default_verdict="supported")
    result = await verify_claim(
        claim,
        claim_text=claim.text,
        catalog=catalog,
        workspace_id=_WS,
        judge=judge,
    )
    assert result.status == "blocked"
    assert result.layer1_issues
    assert result.layer2 is None


@pytest.mark.asyncio
async def test_layer2_blocks_when_judge_unsupported() -> None:
    catalog = _catalog("Participated in API design.")
    text = "Participated in API design."
    claim = _claim(text)

    class _UnsupportedJudge:
        async def judge_claim(self, *, claim_text: str, evidence_excerpt: str) -> object:
            from multiagent_os.cv.verifier import Layer2Result

            _ = claim_text, evidence_excerpt
            return Layer2Result(verdict="unsupported", reason="not grounded")

    result = await verify_claim(
        claim,
        claim_text=text,
        catalog=catalog,
        workspace_id=_WS,
        judge=_UnsupportedJudge(),  # type: ignore[arg-type]
    )
    assert result.status == "blocked"
    assert not result.layer1_issues
    assert result.layer2 is not None


def test_adversarial_case_count() -> None:
    assert len(ADVERSARIAL_CASES) == 25
