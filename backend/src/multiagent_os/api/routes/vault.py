"""Workspace BYOK vault HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status

from multiagent_os.api.schemas.vault import (
    VaultSecretCreate,
    VaultSecretItem,
    VaultSecretList,
    VaultTestResponse,
)
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf
from multiagent_os.vault.service import (
    delete_workspace_secret,
    list_workspace_secrets,
    upsert_workspace_secret,
    verify_workspace_secret,
)

router = APIRouter(prefix="/vault", tags=["vault"])


@router.post("/secrets", dependencies=[Depends(verify_csrf)])
async def add_secret(
    body: VaultSecretCreate,
    ctx: TenantContext,
    session: DbSession,
) -> VaultSecretItem:
    row = await upsert_workspace_secret(
        session,
        workspace_id=ctx.workspace_id,
        provider=body.provider,
        api_key=body.api_key,
    )
    return VaultSecretItem(provider=row.provider, last4=row.last4)


@router.get("/secrets")
async def list_secrets(ctx: TenantContext, session: DbSession) -> VaultSecretList:
    rows = await list_workspace_secrets(session, workspace_id=ctx.workspace_id)
    return VaultSecretList(
        secrets=[VaultSecretItem(provider=row.provider, last4=row.last4) for row in rows],
    )


@router.post("/secrets/{provider}/test", dependencies=[Depends(verify_csrf)])
async def test_secret(provider: str, ctx: TenantContext, session: DbSession) -> VaultTestResponse:
    await verify_workspace_secret(
        session,
        workspace_id=ctx.workspace_id,
        provider=provider,
    )
    return VaultTestResponse(ok=True, provider=provider)


@router.delete("/secrets/{provider}", dependencies=[Depends(verify_csrf)])
async def delete_secret(
    provider: str,
    ctx: TenantContext,
    session: DbSession,
) -> Response:
    deleted = await delete_workspace_secret(
        session,
        workspace_id=ctx.workspace_id,
        provider=provider,
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No key for provider")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
