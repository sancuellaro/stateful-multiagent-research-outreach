"""Agent run leases, run_events payload, LangGraph checkpoint grants helper.

Revision ID: 20260325_0013
Revises: 20260325_0012
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0013"
down_revision: Union[str, Sequence[str], None] = "20260325_0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_runs",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "agent_runs",
        sa.Column("input_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("agent_runs", sa.Column("lease_holder", sa.String(length=64), nullable=True))
    op.add_column(
        "agent_runs",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("agent_runs", sa.Column("last_error", sa.String(length=512), nullable=True))
    op.execute("UPDATE agent_runs SET status = 'pending' WHERE status = 'running'")
    op.alter_column("agent_runs", "user_id", nullable=False)

    op.add_column("run_events", sa.Column("seq", sa.Integer(), nullable=True))
    op.add_column("run_events", sa.Column("node", sa.String(length=128), nullable=True))
    op.add_column(
        "run_events",
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.execute(
        """
        UPDATE run_events re
        SET seq = sub.rn
        FROM (
            SELECT id, row_number() OVER (
                PARTITION BY workspace_id, agent_run_id ORDER BY created_at
            ) AS rn
            FROM run_events
        ) sub
        WHERE re.id = sub.id
        """
    )
    op.alter_column("run_events", "seq", nullable=False)
    op.create_unique_constraint(
        "uq_run_events_run_seq",
        "run_events",
        ["workspace_id", "agent_run_id", "seq"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_run_events_run_seq", "run_events", type_="unique")
    op.drop_column("run_events", "payload")
    op.drop_column("run_events", "node")
    op.drop_column("run_events", "seq")
    op.drop_column("agent_runs", "last_error")
    op.drop_column("agent_runs", "lease_expires_at")
    op.drop_column("agent_runs", "lease_holder")
    op.drop_column("agent_runs", "input_json")
    op.drop_column("agent_runs", "user_id")