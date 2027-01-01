"""Vault columns, LLM usage metering, managed credits.

Revision ID: 20260325_0004
Revises: 20260325_0003
Create Date: 2026-03-25
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0004"
down_revision: Union[str, Sequence[str], None] = "20260325_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "workspaces",
        sa.Column("managed_credits_enabled", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "workspaces",
        sa.Column(
            "managed_credits_balance_usd",
            sa.Numeric(12, 6),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "workspaces",
        sa.Column(
            "managed_credits_reserved_usd",
            sa.Numeric(12, 6),
            nullable=False,
            server_default="0",
        ),
    )

    op.drop_column("api_keys_encrypted", "name")
    op.add_column("api_keys_encrypted", sa.Column("provider", sa.String(length=32), nullable=True))
    op.add_column("api_keys_encrypted", sa.Column("last4", sa.String(length=4), nullable=True))
    op.add_column("api_keys_encrypted", sa.Column("nonce", sa.Text(), nullable=True))
    op.add_column(
        "api_keys_encrypted",
        sa.Column("key_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.execute("DELETE FROM api_keys_encrypted")
    op.alter_column("api_keys_encrypted", "provider", nullable=False)
    op.alter_column("api_keys_encrypted", "last4", nullable=False)
    op.alter_column("api_keys_encrypted", "nonce", nullable=False)
    op.create_unique_constraint(
        "uq_api_keys_workspace_provider",
        "api_keys_encrypted",
        ["workspace_id", "provider"],
    )

    op.drop_column("usage_events", "metric")
    op.drop_column("usage_events", "quantity")
    op.add_column(
        "usage_events",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_usage_events_user",
        "usage_events",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("usage_events", sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("usage_events", sa.Column("node", sa.String(length=128), nullable=True))
    op.add_column(
        "usage_events",
        sa.Column("model", sa.String(length=128), nullable=False, server_default="unknown"),
    )
    op.alter_column("usage_events", "model", server_default=None)
    op.add_column(
        "usage_events",
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "usage_events",
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("usage_events", sa.Column("latency_ms", sa.Integer(), nullable=True))
    op.add_column(
        "usage_events",
        sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False, server_default="0"),
    )
    op.add_column(
        "usage_events",
        sa.Column("key_source", sa.String(length=16), nullable=False, server_default="mock"),
    )
    op.alter_column("usage_events", "key_source", server_default=None)

    op.add_column(
        "knowledge_chunks",
        sa.Column("embedding_model", sa.String(length=128), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("knowledge_chunks", "embedding_model")

    op.drop_column("usage_events", "key_source")
    op.drop_column("usage_events", "cost_usd")
    op.drop_column("usage_events", "latency_ms")
    op.drop_column("usage_events", "output_tokens")
    op.drop_column("usage_events", "input_tokens")
    op.drop_column("usage_events", "model")
    op.drop_column("usage_events", "node")
    op.drop_column("usage_events", "run_id")
    op.drop_constraint("fk_usage_events_user", "usage_events", type_="foreignkey")
    op.drop_column("usage_events", "user_id")
    op.add_column(
        "usage_events",
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "usage_events",
        sa.Column("metric", sa.String(length=64), nullable=False, server_default="llm"),
    )

    op.drop_constraint("uq_api_keys_workspace_provider", "api_keys_encrypted", type_="unique")
    op.drop_column("api_keys_encrypted", "key_version")
    op.drop_column("api_keys_encrypted", "nonce")
    op.drop_column("api_keys_encrypted", "last4")
    op.drop_column("api_keys_encrypted", "provider")
    op.add_column("api_keys_encrypted", sa.Column("name", sa.String(length=128), nullable=True))

    op.drop_column("workspaces", "managed_credits_reserved_usd")
    op.drop_column("workspaces", "managed_credits_balance_usd")
    op.drop_column("workspaces", "managed_credits_enabled")