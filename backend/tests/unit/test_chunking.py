"""Unit tests for knowledge chunking."""

from __future__ import annotations

from multiagent_os.knowledge.chunking import chunk_text


def test_chunks_respect_heading_sections() -> None:
    body = """# Project Alpha

Intro paragraph.

## Backend

API work on payments.

## Frontend

React dashboard.
"""
    chunks = chunk_text(body, doc_title="CV", source_format="markdown")
    paths = {c.section_path for c in chunks}
    assert any("Backend" in path for path in paths)
    assert all(c.content for c in chunks)


def test_chunk_token_targets_reasonable_size() -> None:
    body = "Paragraph one.\n\n" + ("word " * 1200)
    chunks = chunk_text(body, doc_title="Notes", source_format="text")
    assert len(chunks) >= 2
    for chunk in chunks:
        assert len(chunk.content) <= 2800
