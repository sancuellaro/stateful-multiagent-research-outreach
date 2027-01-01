"""Parse uploaded CV documents (PDF / Markdown / plain text) in the worker."""

from __future__ import annotations

import re
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from pypdf.generic import DictionaryObject

_PDF_HEADER = b"%PDF-"
_DANGEROUS_PDF_KEYS = frozenset({"/JavaScript", "/JS", "/Launch", "/EmbeddedFile"})


@dataclass(frozen=True)
class ParsedDocument:
    full_text: str
    pages: list[str]
    page_count: int
    media_type: str


class DocumentParseError(ValueError):
    """User-safe parse failure (no stack traces to clients)."""


def sniff_media_type(raw: bytes, declared: str | None) -> str:
    if raw.startswith(_PDF_HEADER):
        return "application/pdf"
    text_declared = (declared or "").split(";")[0].strip().lower()
    if text_declared in {"text/markdown", "text/plain", "text/x-markdown"}:
        return text_declared
    # Heuristic: valid UTF-8 prose without NUL bytes
    if b"\x00" not in raw[:8192]:
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentParseError("Unsupported file content") from exc
        return "text/plain"
    raise DocumentParseError("Unsupported or binary file type")


def _pdf_has_dangerous_features(reader: PdfReader) -> bool:
    root = reader.trailer.get("/Root")
    if isinstance(root, DictionaryObject):
        names = root.get("/Names")
        if isinstance(names, DictionaryObject) and names.get("/JavaScript"):
            return True
    for page in reader.pages:
        obj = page.get_object()
        if not isinstance(obj, DictionaryObject):
            continue
        for key in obj:
            if str(key) in _DANGEROUS_PDF_KEYS:
                return True
    return False


def parse_document_bytes(
    raw: bytes,
    *,
    media_type: str,
    max_pages: int,
) -> ParsedDocument:
    if media_type == "application/pdf":
        return _parse_pdf(raw, max_pages=max_pages)
    if media_type in {"text/markdown", "text/plain", "text/x-markdown"}:
        return _parse_text(raw, media_type=media_type)
    raise DocumentParseError(f"Unsupported media type: {media_type}")


def _parse_text(raw: bytes, *, media_type: str) -> ParsedDocument:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DocumentParseError("Text file must be UTF-8") from exc
    if not text.strip():
        raise DocumentParseError("Empty document")
    return ParsedDocument(
        full_text=text,
        pages=[text],
        page_count=1,
        media_type=media_type,
    )


def _parse_pdf(raw: bytes, *, max_pages: int) -> ParsedDocument:
    try:
        reader = PdfReader(BytesIO(raw), strict=True)
    except PdfReadError as exc:
        raise DocumentParseError("Invalid or corrupted PDF") from exc
    if _pdf_has_dangerous_features(reader):
        raise DocumentParseError("PDF macros or embedded actions are not allowed")
    if len(reader.pages) > max_pages:
        raise DocumentParseError(f"PDF exceeds maximum page limit ({max_pages})")
    pages: list[str] = []
    for _index, page in enumerate(reader.pages, start=1):
        extracted = page.extract_text() or ""
        pages.append(extracted)
    full_text = "\n\n".join(
        f"--- page {index} ---\n{content}" for index, content in enumerate(pages, start=1)
    )
    if not re.sub(r"\s+", "", full_text):
        raise DocumentParseError("No extractable text in PDF")
    return ParsedDocument(
        full_text=full_text,
        pages=pages,
        page_count=len(pages),
        media_type="application/pdf",
    )
