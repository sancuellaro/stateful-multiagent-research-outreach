"""Auth refresh rotation and signup invite fields.

Revision ID: 20260325_0003
Revises: 20260325_0002
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0003"
down_revision: Union[str, Sequence[str], None] = "20260325_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "refresh_tokens",
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "refresh_tokens",
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "refresh_tokens",
        sa.Column(
            "replaced_by_token_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("refresh_tokens.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)

    op.execute("UPDATE refresh_tokens SET family_id = gen_random_uuid() WHERE family_id IS NULL")
    op.alter_column("refresh_tokens", "family_id", nullable=False)

    op.add_column("invites", sa.Column("used_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "invites",
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "invites",
        sa.Column("invite_kind", sa.String(length=32), nullable=False, server_default="signup"),
    )
    op.alter_column("invites", "workspace_id", existing_type=postgresql.UUID(), nullable=True)
    op.alter_column("invites", "email", existing_type=sa.String(length=320), nullable=True)


def downgrade() -> None:
    op.alter_column("invites", "email", nullable=False)
    op.alter_column("invites", "workspace_id", nullable=False)
    op.drop_column("invites", "invite_kind")
    op.drop_column("invites", "created_by_user_id")
    op.drop_column("invites", "used_at")

    op.drop_index("ix_refresh_tokens_token_hash", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_column("refresh_tokens", "replaced_by_token_id")
    op.drop_column("refresh_tokens", "revoked_at")
    op.drop_column("refresh_tokens", "family_id")