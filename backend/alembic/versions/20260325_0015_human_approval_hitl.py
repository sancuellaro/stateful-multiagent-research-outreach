"""Approvals HITL columns and constraints.

Revision ID: 20260325_0015
Revises: 20260325_0014
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0015"
down_revision: Union[str, Sequence[str], None] = "20260325_0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "approvals",
        sa.Column("agent_run_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "approvals",
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column("approvals", sa.Column("artifact_type", sa.String(length=64), nullable=True))
    op.add_column(
        "approvals",
        sa.Column("artifact_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column("approvals", sa.Column("content_sha256", sa.String(length=64), nullable=True))
    op.add_column(
        "approvals",
        sa.Column("artifact_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("approvals", sa.Column("decided_by", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column(
        "approvals",
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("approvals", sa.Column("comment", sa.Text(), nullable=True))
    op.add_column("approvals", sa.Column("reject_reason", sa.Text(), nullable=True))
    op.add_column("approvals", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.add_column(
        "approvals",
        sa.Column("decision_idempotency_key", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "approvals",
        sa.Column("resume_payload_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_unique_constraint(
        "uq_approvals_workspace_idempotency",
        "approvals",
        ["workspace_id", "idempotency_key"],
    )
    op.create_unique_constraint(
        "uq_approvals_workspace_decision_idempotency",
        "approvals",
        ["workspace_id", "decision_idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_approvals_workspace_decision_idempotency", "approvals", type_="unique")
    op.drop_constraint("uq_approvals_workspace_idempotency", "approvals", type_="unique")
    op.drop_column("approvals", "resume_payload_json")
    op.drop_column("approvals", "decision_idempotency_key")
    op.drop_column("approvals", "idempotency_key")
    op.drop_column("approvals", "reject_reason")
    op.drop_column("approvals", "comment")
    op.drop_column("approvals", "decided_at")
    op.drop_column("approvals", "decided_by")
    op.drop_column("approvals", "artifact_json")
    op.drop_column("approvals", "content_sha256")
    op.drop_column("approvals", "artifact_version")
    op.drop_column("approvals", "artifact_type")
    op.drop_column("approvals", "owner_user_id")
    op.drop_column("approvals", "agent_run_id")