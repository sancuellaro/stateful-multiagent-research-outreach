from collections.abc import Callable
from typing import Any

class PostgresError(Exception): ...

class Connection:
    async def add_listener(
        self,
        channel: str,
        callback: Callable[[Connection, int, str, str], Any],
    ) -> None: ...
    async def remove_listener(
        self,
        channel: str,
        callback: Callable[[Connection, int, str, str], Any],
    ) -> None: ...
    async def close(self) -> None: ...

async def connect(dsn: str | None = None, **kwargs: Any) -> Connection: ...
