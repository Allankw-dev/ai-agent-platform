import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.context import OrgContext
from app.api.deps import SessionDep, require
from app.core.permissions import Permission
from app.schemas.api_key import ApiKeyCreate, ApiKeyCreated, ApiKeyRead
from app.schemas.common import Page
from app.services import api_keys as key_service

router = APIRouter(prefix="/organizations/{org_id}/api-keys", tags=["api keys"])

CanManage = Annotated[OrgContext, Depends(require(Permission.API_KEYS_MANAGE))]


@router.post("", response_model=ApiKeyCreated, status_code=201)
async def create_api_key(body: ApiKeyCreate, ctx: CanManage, session: SessionDep) -> ApiKeyCreated:
    """Create a key. The response is the only time the key itself is shown: store it now."""
    return await key_service.create(session, ctx, body)


@router.get("", response_model=Page[ApiKeyRead])
async def list_api_keys(
    ctx: CanManage,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ApiKeyRead]:
    items, total = await key_service.list_keys(session, ctx, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{key_id}", response_model=ApiKeyRead)
async def get_api_key(key_id: uuid.UUID, ctx: CanManage, session: SessionDep) -> ApiKeyRead:
    return await key_service.get(session, ctx, key_id)


@router.post("/{key_id}/rotate", response_model=ApiKeyCreated, status_code=201)
async def rotate_api_key(key_id: uuid.UUID, ctx: CanManage, session: SessionDep) -> ApiKeyCreated:
    """Make a new key with the same settings. The old one keeps working until you revoke it."""
    return await key_service.rotate(session, ctx, key_id)


@router.post("/{key_id}/revoke", response_model=ApiKeyRead)
async def revoke_api_key(key_id: uuid.UUID, ctx: CanManage, session: SessionDep) -> ApiKeyRead:
    """Stop the key working, immediately and for good."""
    return await key_service.revoke(session, ctx, key_id)
