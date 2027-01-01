"""Job discovery watchlists and discovered job metadata.

Revision ID: 20260325_0009
Revises: 20260325_0008
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0009"
down_revision: Union[str, Sequence[str], None] = "20260325_0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("job_sources", sa.Column("provider", sa.String(length=32), nullable=False, server_default="greenhouse"))
    op.add_column("job_sources", sa.Column("board_token", sa.String(length=128), nullable=False, server_default=""))
    op.add_column("job_sources", sa.Column("keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("job_sources", sa.Column("remote_only", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("job_sources", sa.Column("region_filter", sa.String(length=128), nullable=True))
    op.add_column("job_sources", sa.Column("lever_region", sa.String(length=8), nullable=False, server_default="us"))
    op.add_column("job_sources", sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"))
    op.add_column(
        "job_sources",
        sa.Column("last_refresh_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.alter_column("jobs", "company_id", existing_type=postgresql.UUID(), nullable=True)

    op.add_column("jobs", sa.Column("job_source_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("jobs", sa.Column("external_id", sa.String(length=256), nullable=True))
    op.add_column("jobs", sa.Column("company_name", sa.String(length=255), nullable=False, server_default=""))
    op.add_column("jobs", sa.Column("location", sa.String(length=512), nullable=True))
    op.add_column("jobs", sa.Column("apply_url", sa.String(length=2048), nullable=True))
    op.add_column("jobs", sa.Column("description_text", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("is_remote", sa.Boolean(), nullable=True))
    op.add_column("jobs", sa.Column("salary_min", sa.Numeric(14, 2), nullable=True))
    op.add_column("jobs", sa.Column("salary_max", sa.Numeric(14, 2), nullable=True))
    op.add_column("jobs", sa.Column("salary_currency", sa.String(length=8), nullable=True))
    op.add_column("jobs", sa.Column("raw_payload_hash", sa.String(length=64), nullable=True))
    op.add_column("jobs", sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))

    op.create_unique_constraint(
        "uq_jobs_workspace_source_external",
        "jobs",
        ["workspace_id", "job_source_id", "external_id"],
    )
    op.create_foreign_key(
        "fk_jobs_source_workspace",
        "jobs",
        "job_sources",
        ["workspace_id", "job_source_id"],
        ["workspace_id", "id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_jobs_source_workspace", "jobs", type_="foreignkey")
    op.drop_constraint("uq_jobs_workspace_source_external", "jobs", type_="unique")
    for column in (
        "closed_at",
        "last_seen_at",
        "first_seen_at",
        "raw_payload_hash",
        "salary_currency",
        "salary_max",
        "salary_min",
        "is_remote",
        "description_text",
        "apply_url",
        "location",
        "company_name",
        "external_id",
        "job_source_id",
    ):
        op.drop_column("jobs", column)
    op.alter_column("jobs", "company_id", existing_type=postgresql.UUID(), nullable=False)

    for column in (
        "last_refresh_at",
        "enabled",
        "lever_region",
        "region_filter",
        "remote_only",
        "keywords",
        "board_token",
        "provider",
    ):
        op.drop_column("job_sources", column)