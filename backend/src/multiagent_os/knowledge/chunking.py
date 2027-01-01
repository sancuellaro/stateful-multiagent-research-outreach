"""Structure-aware document chunking for knowledge ingestion."""

from __future__ import annotations

import re
from dataclasses import dataclass

_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")

_DEFAULT_TARGET_CHARS = 2000
_DEFAULT_OVERLAP_CHARS = 200
_MAX_CHARS = 2600


@dataclass(frozen=True)
class ChunkDraft:
    content: str
    section_title: str
    section_path: str
    chunk_index: int


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _split_paragraphs(block: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"\n\s*\n", block) if p.strip()]
    return parts if parts else ([block.strip()] if block.strip() else [])


def _merge_small_paragraphs(paragraphs: list[str], *, target_chars: int) -> list[str]:
    merged: list[str] = []
    buffer = ""
    for para in paragraphs:
        candidate = f"{buffer}\n\n{para}".strip() if buffer else para
        if len(candidate) <= target_chars or not buffer:
            buffer = candidate
            continue
        merged.append(buffer)
        buffer = para
    if buffer:
        merged.append(buffer)
    return merged


def _pack_with_overlap(units: list[str], *, target_chars: int, overlap_chars: int) -> list[str]:
    if not units:
        return []
    chunks: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n\n{unit}".strip() if current else unit
        if len(candidate) <= _MAX_CHARS:
            if len(candidate) >= target_chars and current:
                chunks.append(current)
                tail = current[-overlap_chars:] if overlap_chars else ""
                current = f"{tail}\n\n{unit}".strip() if tail else unit
            else:
                current = candidate
            continue
        if current:
            chunks.append(current)
        if len(unit) <= _MAX_CHARS:
            current = unit
            continue
        step = max(1, target_chars - overlap_chars)
        start = 0
        while start < len(unit):
            piece = unit[start : start + target_chars]
            chunks.append(piece)
            start += step
        current = ""
    if current:
        chunks.append(current)
    return chunks


def chunk_text(
    body: str,
    *,
    doc_title: str,
    source_format: str = "markdown",
) -> list[ChunkDraft]:
    """Chunk by headings (markdown) or paragraphs, targeting ~400-600 tokens."""
    target_chars = _DEFAULT_TARGET_CHARS
    overlap_chars = _DEFAULT_OVERLAP_CHARS
    lines = body.replace("\r\n", "\n").split("\n")
    sections: list[tuple[str, str, str]] = []
    path_stack: list[str] = []
    title = ""
    buffer: list[str] = []

    def flush_buffer() -> None:
        nonlocal buffer
        if not buffer:
            return
        block = "\n".join(buffer).strip()
        buffer = []
        if block:
            path = " / ".join(path_stack) if path_stack else doc_title
            sections.append((title or doc_title, path, block))

    if source_format == "markdown":
        for line in lines:
            match = _HEADING.match(line)
            if match:
                flush_buffer()
                level = len(match.group(1))
                heading = match.group(2).strip()
                title = heading
                path_stack = path_stack[: level - 1]
                path_stack.append(heading)
                continue
            buffer.append(line)
        flush_buffer()
    elif body.strip():
        sections = [(doc_title, doc_title, body.strip())]

    drafts: list[ChunkDraft] = []
    index = 0
    for section_title, section_path, block in sections:
        paragraphs = _merge_small_paragraphs(
            _split_paragraphs(block),
            target_chars=target_chars,
        )
        for piece in _pack_with_overlap(
            paragraphs,
            target_chars=target_chars,
            overlap_chars=overlap_chars,
        ):
            if not piece.strip():
                continue
            drafts.append(
                ChunkDraft(
                    content=piece.strip(),
                    section_title=section_title,
                    section_path=section_path,
                    chunk_index=index,
                )
            )
            index += 1
            if _estimate_tokens(piece) > 700:
                continue
    return drafts
