"""ATS-friendly PDF via WeasyPrint."""

from __future__ import annotations

from pathlib import Path

from multiagent_os.cv.render.view import CvRenderView


def _assets_root() -> Path:
    return Path(__file__).resolve().parent / "assets"


def render_cv_pdf(view: CvRenderView) -> bytes:
    from weasyprint import HTML

    from multiagent_os.cv.render.html import render_cv_html
    from multiagent_os.cv.render.url_fetcher import make_safe_url_fetcher

    assets = _assets_root()
    html = render_cv_html(view)
    base_url = (assets / "templates").as_uri() + "/"
    pdf = HTML(
        string=html,
        base_url=base_url,
        url_fetcher=make_safe_url_fetcher(assets),
    ).write_pdf(stylesheets=[str(assets / "print.css")])
    if not isinstance(pdf, (bytes, bytearray)):
        msg = "WeasyPrint did not return PDF bytes"
        raise TypeError(msg)
    return bytes(pdf)
