"""CV PDF and LaTeX export (ATS-readable)."""

from __future__ import annotations

import uuid
from datetime import date
from io import BytesIO

import pytest
from pypdf import PdfReader

from multiagent_os.core.exceptions import ForbiddenError
from multiagent_os.cv.render import (
    assert_download_allowed,
    build_render_view,
    final_export_allowed,
    latex_escape,
    render_cv_in_worker,
    render_cv_latex,
    render_cv_pdf,
)
from multiagent_os.cv.render.url_fetcher import BlockedUrlError, make_safe_url_fetcher
from multiagent_os.cv.schema import (
    Claim,
    CVDocument,
    CvHeader,
    EvidenceCatalog,
    EvidenceRecord,
    EvidenceRef,
    ExperienceEntry,
    SkillsGroup,
)

_WS = uuid.uuid4()
_E1 = uuid.uuid4()


def _document() -> tuple[CVDocument, EvidenceCatalog]:
    record = EvidenceRecord(
        id=_E1,
        workspace_id=_WS,
        status="verified",
        title="Ingeniero",
        organization="Niño & Co",
        start_date=date(2021, 3, 1),
        end_date=date(2024, 6, 1),
        summary="Mejoras del 15% en APIs con Python #core.",
    )
    catalog = EvidenceCatalog.from_records([record], workspace_id=_WS)
    ref = EvidenceRef(evidence_id=_E1)
    doc = CVDocument(
        header=CvHeader(
            full_name="María Niño",
            email="maria@example.com",
            location="Bogotá",
        ),
        headline=Claim(id="h1", text="Backend con énfasis en datos", evidence_ids=[_E1]),
        summary_sentences=[
            Claim(
                id="s1",
                text="Trabajo con Python, PostgreSQL y APIs REST.",
                evidence_ids=[_E1],
            ),
        ],
        skills_groups=[
            SkillsGroup(
                name="Skills",
                items=[
                    Claim(
                        id="sk1",
                        text="Python · PostgreSQL · diseño de APIs",
                        evidence_ids=[_E1],
                    ),
                ],
            ),
        ],
        experience=[
            ExperienceEntry(
                role_title=ref,
                organization=ref,
                start_date=ref,
                end_date=ref,
                bullets=[
                    Claim(
                        id="b1",
                        text="Mejoras del 15% en latencia; pipeline_v2 y #observability.",
                        evidence_ids=[_E1],
                    ),
                ],
            ),
        ],
        language="es",
    )
    return doc, catalog


def _require_weasyprint() -> None:
    try:
        import weasyprint  # noqa: F401
    except OSError as exc:
        pytest.skip(f"weasyprint unavailable: {exc}")


def test_latex_escape_specials() -> None:
    raw = r"100% A&B _test #tag \{brace\} \\ tail"
    escaped = latex_escape(raw)
    assert r"\%" in escaped
    assert r"\&" in escaped
    assert r"\_" in escaped
    assert r"\#" in escaped
    assert r"\{" in escaped


def test_url_fetcher_blocks_network(tmp_path) -> None:
    fetcher = make_safe_url_fetcher(tmp_path)
    with pytest.raises(BlockedUrlError):
        fetcher("https://evil.example/font.woff2")


def test_export_policy_final_requires_verified_and_approved() -> None:
    assert not final_export_allowed(
        export_unlocked=True,
        artifact_verified=False,
        human_approved=True,
    )
    with pytest.raises(ForbiddenError):
        assert_download_allowed(
            final=True,
            export_unlocked=True,
            artifact_verified=True,
            human_approved=False,
        )


def test_pdf_text_order_and_page_count() -> None:
    _require_weasyprint()
    doc, catalog = _document()
    view = build_render_view(doc, catalog, is_draft=False)
    pdf_bytes = render_cv_pdf(view)
    reader = PdfReader(BytesIO(pdf_bytes))
    assert 1 <= len(reader.pages) <= 2
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert text.index("María") < text.index("Experience")
    assert "Python" in text
    assert "15" in text


def test_draft_watermark_in_html() -> None:
    from multiagent_os.cv.render.html import render_cv_html

    doc, catalog = _document()
    view = build_render_view(doc, catalog, is_draft=True)
    html = render_cv_html(view)
    assert 'class="draft"' in html or "draft" in html
    final_html = render_cv_html(build_render_view(doc, catalog, is_draft=False))
    assert "draft" not in final_html.split("stylesheet")[0]


def test_special_characters_survive_tex() -> None:
    doc, catalog = _document()
    view = build_render_view(doc, catalog, is_draft=True)
    tex = render_cv_latex(view)
    assert "Niño" in tex
    assert r"\%" in tex
    assert r"\&" in tex
    assert r"\#" in tex
    assert r"\_" in tex


def test_special_characters_survive_pdf() -> None:
    _require_weasyprint()
    doc, catalog = _document()
    view = build_render_view(doc, catalog, is_draft=True)
    artifacts = render_cv_in_worker(view, timeout_seconds=60)
    reader = PdfReader(BytesIO(artifacts.pdf_bytes))
    text = reader.pages[0].extract_text() or ""
    assert "María" in text or "Maria" in text
    assert "15" in text
