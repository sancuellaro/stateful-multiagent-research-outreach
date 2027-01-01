"""Knowledge chunks FTS/HNSW and task_queue retry metadata.

Revision ID: 20260325_0008
Revises: 20260325_0007
"""

from __future__ import annotations

import os
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0008"
down_revision: Union[str, Sequence[str], None] = "20260325_0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_IMMUTABLE_UNACCENT = """
CREATE OR REPLACE FUNCTION public.immutable_unaccent(text)
RETURNS text AS $$
  SELECT unaccent('unaccent', $1)
$$ LANGUAGE sql IMMUTABLE PARALLEL SAFE;
"""


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
    bind.execute(text(_IMMUTABLE_UNACCENT))

    op.add_column(
        "task_queue",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "task_queue",
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
    )
    op.add_column(
        "task_queue",
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "task_queue",
        sa.Column("last_error", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "task_queue",
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
    )
    op.create_index("ix_task_queue_idempotency_key", "task_queue", ["idempotency_key"])

    op.add_column(
        "knowledge_docs",
        sa.Column("body_text", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "knowledge_docs",
        sa.Column("source_type", sa.String(length=32), nullable=False, server_default="pasted_text"),
    )
    op.add_column(
        "knowledge_docs",
        sa.Column("source_format", sa.String(length=32), nullable=False, server_default="markdown"),
    )
    op.add_column(
        "knowledge_docs",
        sa.Column("source_ref_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "knowledge_docs",
        sa.Column("ingestion_status", sa.String(length=32), nullable=False, server_default="pending"),
    )
    op.add_column(
        "knowledge_docs",
        sa.Column("last_ingested_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column(
        "knowledge_chunks",
        sa.Column("content_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "knowledge_chunks",
        sa.Column("chunk_index", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "knowledge_chunks",
        sa.Column(
            "chunk_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    bind.execute(
        text(
            """
            UPDATE knowledge_chunks
            SET content_hash = encode(sha256(convert_to(content, 'UTF8')), 'hex')
            WHERE content_hash IS NULL AND content IS NOT NULL
            """
        )
    )
    bind.execute(text("DELETE FROM knowledge_chunks WHERE content_hash IS NULL"))
    op.alter_column("knowledge_chunks", "content_hash", nullable=False)

    op.drop_constraint("fk_knowledge_chunks_doc_workspace", "knowledge_chunks", type_="foreignkey")
    op.create_foreign_key(
        "fk_knowledge_chunks_doc_workspace",
        "knowledge_chunks",
        "knowledge_docs",
        ["workspace_id", "knowledge_doc_id"],
        ["workspace_id", "id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "uq_knowledge_chunks_doc_hash",
        "knowledge_chunks",
        ["workspace_id", "knowledge_doc_id", "content_hash"],
    )

    bind.execute(
        text(
            """
            ALTER TABLE knowledge_chunks
            ADD COLUMN tsv tsvector GENERATED ALWAYS AS (
              setweight(
                to_tsvector(
                  'english',
                  immutable_unaccent(
                    coalesce(chunk_metadata->>'title', '') || ' ' ||
                    coalesce(chunk_metadata->>'section_path', '') || ' ' ||
                    coalesce(content, '')
                  )
                ),
                'A'
              ) ||
              setweight(
                to_tsvector(
                  'spanish',
                  immutable_unaccent(
                    coalesce(chunk_metadata->>'title', '') || ' ' ||
                    coalesce(chunk_metadata->>'section_path', '') || ' ' ||
                    coalesce(content, '')
                  )
                ),
                'B'
              )
            ) STORED
            """
        )
    )
    bind.execute(
        text(
            "CREATE INDEX ix_knowledge_chunks_tsv ON knowledge_chunks USING gin (tsv)"
        )
    )
    bind.execute(
        text(
            """
            CREATE INDEX ix_knowledge_chunks_embedding_hnsw
            ON knowledge_chunks
            USING hnsw (embedding vector_cosine_ops)
            """
        )
    )

    op.alter_column("knowledge_docs", "body_text", server_default=None)
    op.alter_column("knowledge_docs", "source_type", server_default=None)
    op.alter_column("knowledge_docs", "source_format", server_default=None)
    op.alter_column("knowledge_docs", "ingestion_status", server_default=None)
    op.alter_column("knowledge_chunks", "chunk_index", server_default=None)
    op.alter_column("knowledge_chunks", "chunk_metadata", server_default=None)
    op.alter_column("task_queue", "attempts", server_default=None)
    op.alter_column("task_queue", "max_attempts", server_default=None)

    app_user = os.environ["POSTGRES_APP_USER"]
    admin_user = os.environ.get("MULTIAGENT_ADMIN_DB_USER", "multiagent_admin")
    for role in (app_user, admin_user):
        bind.execute(text(f'GRANT EXECUTE ON FUNCTION public.immutable_unaccent(text) TO "{role}"'))


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("DROP INDEX IF EXISTS ix_knowledge_chunks_embedding_hnsw"))
    bind.execute(text("DROP INDEX IF EXISTS ix_knowledge_chunks_tsv"))
    bind.execute(text("ALTER TABLE knowledge_chunks DROP COLUMN IF EXISTS tsv"))
    op.drop_constraint("uq_knowledge_chunks_doc_hash", "knowledge_chunks", type_="unique")
    op.drop_constraint("fk_knowledge_chunks_doc_workspace", "knowledge_chunks", type_="foreignkey")
    op.create_foreign_key(
        "fk_knowledge_chunks_doc_workspace",
        "knowledge_chunks",
        "knowledge_docs",
        ["workspace_id", "knowledge_doc_id"],
        ["workspace_id", "id"],
    )
    op.drop_column("knowledge_chunks", "chunk_metadata")
    op.drop_column("knowledge_chunks", "chunk_index")
    op.drop_column("knowledge_chunks", "content_hash")
    op.drop_column("knowledge_docs", "last_ingested_at")
    op.drop_column("knowledge_docs", "ingestion_status")
    op.drop_column("knowledge_docs", "source_ref_id")
    op.drop_column("knowledge_docs", "source_format")
    op.drop_column("knowledge_docs", "source_type")
    op.drop_column("knowledge_docs", "body_text")
    op.drop_index("ix_task_queue_idempotency_key", table_name="task_queue")
    op.drop_column("task_queue", "idempotency_key")
    op.drop_column("task_queue", "last_error")
    op.drop_column("task_queue", "next_run_at")
    op.drop_column("task_queue", "max_attempts")
    op.drop_column("task_queue", "attempts")
    bind.execute(text("DROP FUNCTION IF EXISTS public.immutable_unaccent(text)"))