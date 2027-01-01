"""Create LangGraph checkpoint tables (migrate job, superuser) and grant app role."""

from __future__ import annotations

import os
import sys

from psycopg import connect

from multiagent_os.db.checkpoint import sqlalchemy_to_psycopg_dsn


def main() -> None:
    sync_url = os.environ["DATABASE_URL_SYNC"]
    dsn = sqlalchemy_to_psycopg_dsn(sync_url)
    app_user = os.environ["POSTGRES_APP_USER"]

    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(dsn) as checkpointer:
        checkpointer.setup()

    with connect(dsn, autocommit=True) as conn, conn.cursor() as cur:
        for table in (
            "checkpoints",
            "checkpoint_blobs",
            "checkpoint_writes",
            "checkpoint_migrations",
        ):
            cur.execute(
                f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO {app_user}',
            )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"langgraph checkpoint setup failed: {exc}", file=sys.stderr)
        raise
