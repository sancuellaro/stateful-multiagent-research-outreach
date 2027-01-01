"""Company research cache table.

Revision ID: 20260325_0010
Revises: 20260325_0009
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from multiagent_os.db.schema_ops import enable_workspace_id_rls, grant_table_privileges

revision: str = "20260325_0010"
down_revision: Union[str, Sequence[str], None] = "20260325_0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "company_research_cache",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("urls_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("brief_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_company_research_cache_workspace_id"),
        sa.UniqueConstraint("workspace_id", "cache_key", name="uq_company_research_cache_key"),
    )
    op.create_index(
        "ix_company_research_cache_workspace_id",
        "company_research_cache",
        ["workspace_id"],
    )
    bind = op.get_bind()
    enable_workspace_id_rls(bind, "company_research_cache")
    grant_table_privileges(bind, "company_research_cache")


def downgrade() -> None:
    op.drop_index("ix_company_research_cache_workspace_id", table_name="company_research_cache")
    op.drop_table("company_research_cache")