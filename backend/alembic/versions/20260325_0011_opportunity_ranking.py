"""Job dedup columns and opportunity scores.

Revision ID: 20260325_0011
Revises: 20260325_0010
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from multiagent_os.db.schema_ops import enable_workspace_id_rls, grant_table_privileges

revision: str = "20260325_0011"
down_revision: Union[str, Sequence[str], None] = "20260325_0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("canonical_apply_url", sa.String(length=2048), nullable=True))
    op.add_column("jobs", sa.Column("dedup_fingerprint", sa.String(length=1024), nullable=True))
    op.add_column("jobs", sa.Column("duplicate_of_job_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_jobs_duplicate_of_workspace",
        "jobs",
        "jobs",
        ["workspace_id", "duplicate_of_job_id"],
        ["workspace_id", "id"],
    )

    op.create_table(
        "job_opportunity_scores",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("prefilter_score", sa.Numeric(6, 2), nullable=False),
        sa.Column("prefilter_reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("attention_rank", sa.Integer(), nullable=True),
        sa.Column("role_fit_score", sa.Numeric(6, 2), nullable=True),
        sa.Column("score_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("role_fit_matrix", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("scorer_version", sa.String(length=32), nullable=False),
        sa.Column("scored_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stale", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("evidence_fingerprint", sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["workspace_id", "job_id"],
            ["jobs.workspace_id", "jobs.id"],
            name="fk_job_opportunity_scores_job_workspace",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_job_opportunity_scores_workspace_id"),
        sa.UniqueConstraint("workspace_id", "job_id", name="uq_job_opportunity_scores_job"),
    )
    op.create_index(
        "ix_job_opportunity_scores_workspace_id",
        "job_opportunity_scores",
        ["workspace_id"],
    )
    bind = op.get_bind()
    enable_workspace_id_rls(bind, "job_opportunity_scores")
    grant_table_privileges(bind, "job_opportunity_scores")


def downgrade() -> None:
    op.drop_index("ix_job_opportunity_scores_workspace_id", table_name="job_opportunity_scores")
    op.drop_table("job_opportunity_scores")
    op.drop_constraint("fk_jobs_duplicate_of_workspace", "jobs", type_="foreignkey")
    op.drop_column("jobs", "duplicate_of_job_id")
    op.drop_column("jobs", "dedup_fingerprint")
    op.drop_column("jobs", "canonical_apply_url")