"""Eval run metrics and per-case details.

Revision ID: 20260325_0018
Revises: 20260325_0017
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260325_0018"
down_revision: Union[str, Sequence[str], None] = "20260325_0017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("eval_runs", sa.Column("mode", sa.String(length=16), nullable=True))
    op.add_column("eval_runs", sa.Column("dataset_hash", sa.String(length=64), nullable=True))
    op.add_column("eval_runs", sa.Column("measurement_kind", sa.String(length=64), nullable=True))
    op.add_column("eval_runs", sa.Column("rubric_version", sa.String(length=64), nullable=True))
    op.add_column("eval_runs", sa.Column("judge_model", sa.String(length=128), nullable=True))
    op.add_column("eval_runs", sa.Column("model_id", sa.String(length=128), nullable=True))
    op.add_column(
        "eval_runs",
        sa.Column("metrics_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("eval_runs", sa.Column("passed", sa.Boolean(), nullable=True))
    op.add_column(
        "eval_results",
        sa.Column("details_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("eval_results", "details_json")
    op.drop_column("eval_runs", "passed")
    op.drop_column("eval_runs", "metrics_json")
    op.drop_column("eval_runs", "model_id")
    op.drop_column("eval_runs", "judge_model")
    op.drop_column("eval_runs", "rubric_version")
    op.drop_column("eval_runs", "measurement_kind")
    op.drop_column("eval_runs", "dataset_hash")
    op.drop_column("eval_runs", "mode")