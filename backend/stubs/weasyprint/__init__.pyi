from collections.abc import Callable, Sequence
from typing import Any

class HTML:
    def __init__(
        self,
        *,
        string: str | None = None,
        base_url: str | None = None,
        url_fetcher: Callable[..., Any] | None = None,
    ) -> None: ...
    def write_pdf(self, stylesheets: Sequence[str] | None = None) -> bytes: ...
