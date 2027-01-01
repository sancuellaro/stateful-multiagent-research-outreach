"""Outreach draft metadata for pending agent drafts.

Revision ID: 20260325_0014
Revises: 20260325_0013
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0014"
down_revision: Union[str, Sequence[str], None] = "20260325_0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "outreach_drafts",
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
    )
    op.add_column(
        "outreach_drafts",
        sa.Column("channel", sa.String(length=32), nullable=False, server_default="email"),
    )
    op.add_column(
        "outreach_drafts",
        sa.Column(
            "recipient_type",
            sa.String(length=32),
            nullable=False,
            server_default="recruiter",
        ),
    )
    op.add_column(
        "outreach_drafts",
        sa.Column("language", sa.String(length=8), nullable=False, server_default="en"),
    )
    op.add_column(
        "outreach_drafts",
        sa.Column("spanish_formality", sa.String(length=8), nullable=True),
    )
    op.add_column(
        "outreach_drafts",
        sa.Column("claims", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("outreach_drafts", sa.Column("rationale", sa.Text(), nullable=True))
    op.add_column(
        "outreach_drafts",
        sa.Column("follow_up_day", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "outreach_drafts",
        sa.Column("agent_run_id", sa.UUID(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("outreach_drafts", "agent_run_id")
    op.drop_column("outreach_drafts", "follow_up_day")
    op.drop_column("outreach_drafts", "rationale")
    op.drop_column("outreach_drafts", "claims")
    op.drop_column("outreach_drafts", "spanish_formality")
    op.drop_column("outreach_drafts", "language")
    op.drop_column("outreach_drafts", "recipient_type")
    op.drop_column("outreach_drafts", "channel")
    op.drop_column("outreach_drafts", "status")