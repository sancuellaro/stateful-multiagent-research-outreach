"""Multi-tenant schema and row-level security.

Revision ID: 20260325_0002
Revises: 20260324_0001
Create Date: 2026-03-25
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

from multiagent_os.db.schema_ops import (
    apply_audit_immutability,
    apply_row_level_security,
    create_schema,
    drop_schema,
    ensure_database_roles,
    grant_app_privileges,
)

revision: str = "20260325_0002"
down_revision: Union[str, Sequence[str], None] = "20260324_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    create_schema(bind)
    ensure_database_roles(bind)
    apply_row_level_security(bind)
    apply_audit_immutability(bind)
    grant_app_privileges(bind)


def downgrade() -> None:
    bind = op.get_bind()
    drop_schema(bind)