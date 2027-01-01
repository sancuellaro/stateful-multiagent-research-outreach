"""FastAPI application factory and HTTP surface."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from multiagent_os.api.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from multiagent_os.api.routes import admin as admin_routes
from multiagent_os.api.routes import applications as applications_routes
from multiagent_os.api.routes import approvals as approvals_routes
from multiagent_os.api.routes import auth as auth_routes
from multiagent_os.api.routes import cv as cv_routes
from multiagent_os.api.routes import health as health_routes
from multiagent_os.api.routes import imports as imports_routes
from multiagent_os.api.routes import insights as insights_routes
from multiagent_os.api.routes import internal as internal_routes
from multiagent_os.api.routes import knowledge as knowledge_routes
from multiagent_os.api.routes import opportunities as opportunities_routes
from multiagent_os.api.routes import role_fit as role_fit_routes
from multiagent_os.api.routes import runs as runs_routes
from multiagent_os.api.routes import vault as vault_routes
from multiagent_os.api.routes import watchlists as watchlists_routes
from multiagent_os.core.config import Settings, get_settings
from multiagent_os.core.errors import register_exception_handlers
from multiagent_os.core.logging import configure_logging


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    import os

    settings = get_settings()
    configure_logging(json_logs=settings.json_logs)
    checkpointer_cm = None
    if os.environ.get("LANGGRAPH_CHECKPOINTER", "postgres").lower() != "memory":
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        from multiagent_os.db.checkpoint import set_checkpointer, sqlalchemy_to_psycopg_dsn

        dsn = sqlalchemy_to_psycopg_dsn(settings.database_url_sync)
        checkpointer_cm = AsyncPostgresSaver.from_conn_string(dsn)
        saver = await checkpointer_cm.__aenter__()
        set_checkpointer(saver)
    try:
        yield
    finally:
        if checkpointer_cm is not None:
            await checkpointer_cm.__aexit__(None, None, None)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    application = FastAPI(
        title="Stateful Multi-Agent Research & Outreach",
        version="0.1.0",
        lifespan=lifespan,
    )

    register_exception_handlers(application)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-CSRF-Token",
            "X-Request-ID",
            "X-Run-ID",
            "Origin",
        ],
        expose_headers=["Retry-After", "X-Request-ID"],
    )
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(RequestContextMiddleware)

    application.include_router(health_routes.router)
    application.include_router(auth_routes.router)
    application.include_router(admin_routes.router)
    application.include_router(internal_routes.router)
    application.include_router(vault_routes.router)
    application.include_router(imports_routes.router)
    application.include_router(knowledge_routes.router)
    application.include_router(role_fit_routes.router)
    application.include_router(applications_routes.router)
    application.include_router(opportunities_routes.router)
    application.include_router(watchlists_routes.router)
    application.include_router(insights_routes.router)
    application.include_router(runs_routes.router)
    application.include_router(approvals_routes.router)
    application.include_router(cv_routes.router)

    return application


app = create_app()
