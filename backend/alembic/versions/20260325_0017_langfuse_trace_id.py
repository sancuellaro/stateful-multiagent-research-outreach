"""Agent run Langfuse trace correlation.

Revision ID: 20260325_0017
Revises: 20260325_0016
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20260325_0017"
down_revision: Union[str, Sequence[str], None] = "20260325_0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_runs",
        sa.Column("langfuse_trace_id", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agent_runs", "langfuse_trace_id")