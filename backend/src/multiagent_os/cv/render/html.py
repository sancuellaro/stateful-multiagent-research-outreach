"""Jinja2 HTML rendering (autoescape on)."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from multiagent_os.cv.render.view import CvRenderView


def _environment() -> Environment:
    templates = Path(__file__).resolve().parent / "assets" / "templates"
    loader = FileSystemLoader(str(templates))
    return Environment(
        loader=loader,
        autoescape=select_autoescape(enabled_extensions=("html", "xml")),
    )


def render_cv_html(view: CvRenderView) -> str:
    env = _environment()
    template = env.get_template("cv.html")
    return template.render(view=view)
