"""CV version lineage, immutability, application link.

Revision ID: 20260325_0016
Revises: 20260325_0015
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0016"
down_revision: Union[str, Sequence[str], None] = "20260325_0015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_IMMUTABLE_FN = """
CREATE OR REPLACE FUNCTION reject_cv_version_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'cv_versions rows are immutable';
END;
$$;
"""

_IMMUTABLE_TRIGGER = """
DROP TRIGGER IF EXISTS cv_versions_immutable ON cv_versions;
CREATE TRIGGER cv_versions_immutable
  BEFORE UPDATE OR DELETE ON cv_versions
  FOR EACH ROW EXECUTE FUNCTION reject_cv_version_mutation();
"""


def upgrade() -> None:
    op.add_column(
        "cv_versions",
        sa.Column("parent_version_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "cv_versions",
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "cv_versions",
        sa.Column("status", sa.String(length=16), nullable=False, server_default="draft"),
    )
    op.add_column(
        "cv_versions",
        sa.Column(
            "document_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "cv_versions",
        sa.Column(
            "verifier_report_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.add_column(
        "cv_versions",
        sa.Column(
            "prompt_versions_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "cv_versions",
        sa.Column(
            "model_versions_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "cv_versions",
        sa.Column("approval_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "cv_versions",
        sa.Column("pdf_sha256", sa.String(length=64), nullable=True),
    )
    op.add_column("cv_versions", sa.Column("change_reason", sa.Text(), nullable=True))
    op.add_column(
        "cv_versions",
        sa.Column("agent_run_id", postgresql.UUID(as_uuid=True), nullable=True),
    )

    op.create_foreign_key(
        "fk_cv_versions_parent_workspace",
        "cv_versions",
        "cv_versions",
        ["workspace_id", "parent_version_id"],
        ["workspace_id", "id"],
    )
    op.create_foreign_key(
        "fk_cv_versions_job_workspace",
        "cv_versions",
        "jobs",
        ["workspace_id", "job_id"],
        ["workspace_id", "id"],
    )
    op.create_foreign_key(
        "fk_cv_versions_approval_workspace",
        "cv_versions",
        "approvals",
        ["workspace_id", "approval_id"],
        ["workspace_id", "id"],
    )

    op.add_column(
        "applications",
        sa.Column("approved_cv_version_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_applications_approved_cv_workspace",
        "applications",
        "cv_versions",
        ["workspace_id", "approved_cv_version_id"],
        ["workspace_id", "id"],
    )

    op.execute(_IMMUTABLE_FN)
    op.execute(_IMMUTABLE_TRIGGER)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS cv_versions_immutable ON cv_versions")
    op.execute("DROP FUNCTION IF EXISTS reject_cv_version_mutation")
    op.drop_constraint("fk_applications_approved_cv_workspace", "applications", type_="foreignkey")
    op.drop_column("applications", "approved_cv_version_id")
    op.drop_constraint("fk_cv_versions_approval_workspace", "cv_versions", type_="foreignkey")
    op.drop_constraint("fk_cv_versions_job_workspace", "cv_versions", type_="foreignkey")
    op.drop_constraint("fk_cv_versions_parent_workspace", "cv_versions", type_="foreignkey")
    op.drop_column("cv_versions", "agent_run_id")
    op.drop_column("cv_versions", "change_reason")
    op.drop_column("cv_versions", "pdf_sha256")
    op.drop_column("cv_versions", "approval_id")
    op.drop_column("cv_versions", "model_versions_json")
    op.drop_column("cv_versions", "prompt_versions_json")
    op.drop_column("cv_versions", "verifier_report_json")
    op.drop_column("cv_versions", "document_json")
    op.drop_column("cv_versions", "status")
    op.drop_column("cv_versions", "job_id")
    op.drop_column("cv_versions", "parent_version_id")