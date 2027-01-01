"""WeasyPrint URL fetcher: no network, no files outside template assets."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse


class BlockedUrlError(ValueError):
    """Raised when a URL is outside the allowed asset root."""


def make_safe_url_fetcher(
    assets_root: Path,
) -> Callable[..., Any]:
    """Return a WeasyPrint-compatible fetcher limited to ``assets_root``."""
    from weasyprint.urls import URLFetcherResponse

    root = assets_root.resolve()

    def fetcher(url: str, *args: object, **kwargs: object) -> URLFetcherResponse:
        parsed = urlparse(url)
        if parsed.scheme in {"http", "https", "ftp"}:
            msg = "network fetch blocked for CV render"
            raise BlockedUrlError(msg)
        if parsed.scheme == "data":
            msg = "data urls blocked for CV render"
            raise BlockedUrlError(msg)
        if parsed.scheme == "file":
            raw_path = unquote(parsed.path)
            candidate = Path(f"/{parsed.netloc}{raw_path}") if parsed.netloc else Path(raw_path)
        elif parsed.scheme == "":
            candidate = (root / url).resolve()
        else:
            msg = f"unsupported url scheme for CV render: {parsed.scheme}"
            raise BlockedUrlError(msg)

        if not candidate.is_absolute():
            candidate = (root / candidate).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            msg = f"asset outside template root: {candidate}"
            raise BlockedUrlError(msg) from exc
        data = candidate.read_bytes()
        mime = "application/octet-stream"
        suffix = candidate.suffix.lower()
        if suffix == ".css":
            mime = "text/css"
        elif suffix in {".ttf", ".otf"}:
            mime = "font/ttf"
        elif suffix == ".woff2":
            mime = "font/woff2"
        return URLFetcherResponse(
            url,
            body=data,
            headers={"Content-Type": mime},
        )

    return fetcher
