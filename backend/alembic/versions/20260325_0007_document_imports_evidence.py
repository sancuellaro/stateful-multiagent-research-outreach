"""Document imports and evidence extraction columns.

Revision ID: 20260325_0007
Revises: 20260325_0006
"""

from __future__ import annotations

import os
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects import postgresql

from multiagent_os.db.rls import workspace_id_policy_sql

revision: str = "20260325_0007"
down_revision: Union[str, Sequence[str], None] = "20260325_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "task_queue",
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_table(
        "document_imports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("media_type", sa.String(length=128), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("parsed_text", sa.Text(), nullable=True),
        sa.Column("file_bytes", sa.LargeBinary(), nullable=False),
        sa.Column("result_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.String(length=512), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_document_imports_workspace_id"),
    )
    op.add_column(
        "evidences",
        sa.Column("document_import_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "evidences",
        sa.Column("organization", sa.String(length=255), nullable=False, server_default=""),
    )
    op.add_column(
        "evidences",
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
    )
    op.add_column("evidences", sa.Column("source_quote", sa.Text(), nullable=True))
    op.add_column("evidences", sa.Column("page", sa.Integer(), nullable=True))
    op.add_column("evidences", sa.Column("start_date", sa.Date(), nullable=True))
    op.add_column("evidences", sa.Column("end_date", sa.Date(), nullable=True))
    op.add_column("evidences", sa.Column("summary", sa.Text(), nullable=True))
    op.add_column("evidences", sa.Column("validation_flags", postgresql.JSONB(), nullable=True))
    op.create_foreign_key(
        "fk_evidences_import_workspace",
        "evidences",
        "document_imports",
        ["workspace_id", "document_import_id"],
        ["workspace_id", "id"],
    )
    bind = op.get_bind()
    bind.execute(text("ALTER TABLE document_imports ENABLE ROW LEVEL SECURITY"))
    bind.execute(text("ALTER TABLE document_imports FORCE ROW LEVEL SECURITY"))
    bind.execute(text("DROP POLICY IF EXISTS workspace_isolation ON document_imports"))
    bind.execute(text(workspace_id_policy_sql("document_imports")))
    app_user = os.environ["POSTGRES_APP_USER"]
    admin_user = os.environ.get("MULTIAGENT_ADMIN_DB_USER", "multiagent_admin")
    for role in (app_user, admin_user):
        bind.execute(
            text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE document_imports TO "{role}"')
        )


def downgrade() -> None:
    op.drop_constraint("fk_evidences_import_workspace", "evidences", type_="foreignkey")
    op.drop_column("evidences", "validation_flags")
    op.drop_column("evidences", "summary")
    op.drop_column("evidences", "end_date")
    op.drop_column("evidences", "start_date")
    op.drop_column("evidences", "page")
    op.drop_column("evidences", "source_quote")
    op.drop_column("evidences", "status")
    op.drop_column("evidences", "organization")
    op.drop_column("evidences", "document_import_id")
    op.drop_table("document_imports")
    op.drop_column("task_queue", "resource_id")