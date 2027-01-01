"""Feature-flag lookup for agent kill switch / pause gates."""

from __future__ import annotations

import uuid
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import FeatureFlag


class FlagReader(Protocol):
    def is_enabled(self, key: str) -> bool: ...


class StaticFlags:
    """Test double and dev defaults."""

    def __init__(self, values: dict[str, bool] | None = None) -> None:
        self._values = dict(values or {})

    def is_enabled(self, key: str) -> bool:
        return self._values.get(key, True)


async def load_workspace_flags(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> StaticFlags:
    rows = (
        await session.scalars(
            select(FeatureFlag).where(FeatureFlag.workspace_id == workspace_id),
        )
    ).all()
    return StaticFlags({row.flag_key: row.enabled for row in rows})


def agent_flag_key(agent_name: str) -> str:
    return f"agents.{agent_name}"


GLOBAL_AGENT_FLAG = "agents.global"
