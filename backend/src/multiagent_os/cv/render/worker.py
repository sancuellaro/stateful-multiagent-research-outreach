"""Worker-side CV rendering with wall-clock timeout."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from dataclasses import dataclass

from multiagent_os.core.config import get_settings
from multiagent_os.cv.render.latex import render_cv_latex
from multiagent_os.cv.render.pdf import render_cv_pdf
from multiagent_os.cv.render.view import CvRenderView


@dataclass(frozen=True)
class CvRenderArtifacts:
    pdf_bytes: bytes
    latex_source: str


def _render_all(view: CvRenderView) -> CvRenderArtifacts:
    pdf = render_cv_pdf(view)
    tex = render_cv_latex(view)
    return CvRenderArtifacts(pdf_bytes=pdf, latex_source=tex)


def render_cv_in_worker(
    view: CvRenderView,
    *,
    timeout_seconds: int | None = None,
) -> CvRenderArtifacts:
    settings = get_settings()
    limit = timeout_seconds or settings.cv_render_timeout_seconds
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_render_all, view)
        try:
            return future.result(timeout=limit)
        except FuturesTimeoutError as exc:
            msg = f"CV render exceeded {limit}s timeout"
            raise TimeoutError(msg) from exc
