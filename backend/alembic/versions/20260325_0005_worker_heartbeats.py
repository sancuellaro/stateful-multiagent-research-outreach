"""Worker heartbeat table for /readyz.

Revision ID: 20260325_0005
Revises: 20260325_0004
Create Date: 2026-03-25
"""

from __future__ import annotations

from typing import Sequence, Union

import os

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision: str = "20260325_0005"
down_revision: Union[str, Sequence[str], None] = "20260325_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "worker_heartbeats",
        sa.Column("worker_name", sa.String(length=64), primary_key=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
    )
    bind = op.get_bind()
    app_user = os.environ["POSTGRES_APP_USER"]
    admin_user = os.environ.get("MULTIAGENT_ADMIN_DB_USER", "multiagent_admin")
    for role in (app_user, admin_user):
        bind.execute(
            text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE worker_heartbeats TO "{role}"')
        )


def downgrade() -> None:
    op.drop_table("worker_heartbeats")