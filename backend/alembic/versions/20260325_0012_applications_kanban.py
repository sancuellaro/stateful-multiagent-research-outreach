"""Application Kanban columns, events audit fields, metadata.

Revision ID: 20260325_0012
Revises: 20260325_0011
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0012"
down_revision: Union[str, Sequence[str], None] = "20260325_0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE applications SET status = 'saved' WHERE status = 'draft'")
    op.add_column(
        "applications",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "applications",
        sa.Column(
            "user_notes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column(
        "applications",
        sa.Column(
            "contacts",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column("applications", sa.Column("next_action", sa.String(length=512), nullable=True))
    op.add_column("applications", sa.Column("due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "applications",
        sa.Column(
            "follow_ups",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
    )
    op.create_unique_constraint(
        "uq_applications_workspace_job",
        "applications",
        ["workspace_id", "job_id"],
    )

    op.add_column(
        "application_events",
        sa.Column("actor_type", sa.String(length=16), nullable=False, server_default="user"),
    )
    op.add_column(
        "application_events",
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "application_events",
        sa.Column("from_status", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "application_events",
        sa.Column("to_status", sa.String(length=32), nullable=True),
    )
    op.add_column("application_events", sa.Column("note", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("application_events", "note")
    op.drop_column("application_events", "to_status")
    op.drop_column("application_events", "from_status")
    op.drop_column("application_events", "actor_user_id")
    op.drop_column("application_events", "actor_type")
    op.drop_constraint("uq_applications_workspace_job", "applications", type_="unique")
    op.drop_column("applications", "follow_ups")
    op.drop_column("applications", "due_at")
    op.drop_column("applications", "next_action")
    op.drop_column("applications", "contacts")
    op.drop_column("applications", "user_notes")
    op.drop_column("applications", "version")