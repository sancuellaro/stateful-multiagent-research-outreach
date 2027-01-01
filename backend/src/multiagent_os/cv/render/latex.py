"""LaTeX source export (no server-side compilation)."""

from __future__ import annotations

from multiagent_os.cv.render.view import CvRenderView, ExperienceView


def latex_escape(text: str) -> str:
    mapping = {
        "\\": r"\textbackslash{}",
        "{": r"\{",
        "}": r"\}",
        "#": r"\#",
        "$": r"\$",
        "%": r"\%",
        "&": r"\&",
        "_": r"\_",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    out: list[str] = []
    for char in text:
        out.append(mapping.get(char, char))
    return "".join(out)


def _section(title: str, body: str) -> str:
    if not body.strip():
        return ""
    return f"\\section*{{{latex_escape(title)}}}\n{body}\n"


def _experience_block(rows: list[ExperienceView]) -> str:
    lines: list[str] = []
    for row in rows:
        header = (
            f"\\textbf{{{latex_escape(row.role_title)}}} "
            f"--- {latex_escape(row.organization)} "
            f"({latex_escape(row.date_range)})"
        )
        lines.append(header)
        if row.bullets:
            lines.append("\\begin{itemize}")
            for bullet in row.bullets:
                lines.append(f"\\item {latex_escape(bullet)}")
            lines.append("\\end{itemize}")
    return "\n".join(lines)


def render_cv_latex(view: CvRenderView) -> str:
    parts = [
        r"\documentclass[11pt]{article}",
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage[T1]{fontenc}",
        r"\usepackage{parskip}",
        r"\usepackage[hidelinks]{hyperref}",
        r"\begin{document}",
        f"{{\\LARGE {latex_escape(view.full_name)}}}\\\\",
        f"{latex_escape(view.contact_line)}\\\\",
    ]
    if view.is_draft:
        parts.append(r"\begin{center}\textbf{DRAFT}\end{center}")
    if view.headline:
        parts.append(f"\\textit{{{latex_escape(view.headline)}}}\\\\")
    if view.summary_lines:
        summary = " ".join(latex_escape(line) for line in view.summary_lines)
        parts.append(_section("Summary", summary))
    if view.skill_lines:
        skills = " · ".join(latex_escape(line) for line in view.skill_lines)
        parts.append(_section("Skills", skills))
    if view.experience:
        parts.append(_section("Experience", _experience_block(view.experience)))
    if view.education_lines:
        edu = "\n".join(latex_escape(line) for line in view.education_lines)
        parts.append(_section("Education", edu))
    if view.language_lines:
        langs = " · ".join(latex_escape(line) for line in view.language_lines)
        parts.append(_section("Languages", langs))
    parts.append(r"\end{document}")
    return "\n".join(parts) + "\n"
