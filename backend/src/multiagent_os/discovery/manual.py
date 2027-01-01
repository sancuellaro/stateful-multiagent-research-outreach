"""Manual job text or a public page URL (via safe_fetch)."""

from __future__ import annotations

import hashlib
import uuid

from multiagent_os.core.safe_fetch import safe_fetch_public_page
from multiagent_os.core.untrusted import html_to_clean_text, wrap
from multiagent_os.discovery.types import NormalizedJob


class ManualJobSource:
    def __init__(
        self,
        *,
        title: str,
        description_text: str | None = None,
        apply_url: str | None = None,
        company_name: str | None = None,
        page_url: str | None = None,
    ) -> None:
        self._title = title.strip()
        self._description_text = description_text
        self._apply_url = apply_url
        self._company_name = company_name
        self._page_url = page_url

    async def list_jobs(self) -> list[NormalizedJob]:
        description = self._description_text
        apply_url = self._apply_url or self._page_url
        if self._page_url:
            fetched = await safe_fetch_public_page(self._page_url)
            if fetched.content_type == "text/plain":
                body_text = fetched.body.decode("utf-8", errors="replace")
            else:
                body_text = html_to_clean_text(fetched.body)
            wrapped, _flags = wrap(body_text, source=fetched.final_url)
            description = wrapped
            apply_url = apply_url or fetched.final_url
        if not apply_url:
            apply_url = f"manual://{uuid.uuid4()}"
        external_id = hashlib.sha256(
            f"{self._title}:{apply_url}".encode(),
        ).hexdigest()[:32]
        return [
            NormalizedJob(
                external_id=external_id,
                title=self._title,
                company_name=self._company_name,
                location=None,
                apply_url=apply_url,
                description_text=description,
                is_remote=None,
                provider="manual",
                raw_payload={"title": self._title, "apply_url": apply_url},
            ),
        ]
