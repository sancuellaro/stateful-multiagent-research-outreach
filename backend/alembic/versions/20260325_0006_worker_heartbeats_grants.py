"""Grant privileges on worker_heartbeats.

Revision ID: 20260325_0006
Revises: 20260325_0005
Create Date: 2026-03-25
"""

from __future__ import annotations

import os
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "20260325_0006"
down_revision: Union[str, Sequence[str], None] = "20260325_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    app_user = os.environ["POSTGRES_APP_USER"]
    admin_user = os.environ.get("MULTIAGENT_ADMIN_DB_USER", "multiagent_admin")
    for role in (app_user, admin_user):
        bind.execute(
            text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE worker_heartbeats TO "{role}"')
        )


def downgrade() -> None:
    pass