"""Unique workspace bucket key for run-creation rate limits.

Revision ID: 20260325_0019
Revises: 20260325_0018
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "20260325_0019"
down_revision: Union[str, Sequence[str], None] = "20260325_0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_rate_limit_buckets_workspace_bucket",
        "rate_limit_buckets",
        ["workspace_id", "bucket_key"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_rate_limit_buckets_workspace_bucket",
        "rate_limit_buckets",
        type_="unique",
    )
