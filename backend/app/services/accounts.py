"""Deleting your own account (DELETE /auth/me). See docs/auth.md, "Deleting an account"."""

import structlog
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.tenancy import use_tenant
from app.models.identity import User
from app.repositories import accounts
from app.services import audit

log = structlog.get_logger()


def _same_address(typed: str, address: str) -> bool:
    return typed.strip().lower() == address.strip().lower()


def _sole_owner(names: list[str]) -> ApiError:
    listed = ", ".join(names)
    return ApiError(
        409,
        "sole_owner",
        f"You are the only owner of {listed}. Make someone else an owner, or delete "
        f"{'it' if len(names) == 1 else 'them'}, before you delete your account.",
    )


async def delete_account(session: AsyncSession, user: User, confirm_email: str) -> None:
    """Delete the signed-in person's account, in one transaction, or change nothing."""
    if not _same_address(confirm_email, user.email):
        raise ApiError(
            422, "confirmation_mismatch", "Type the email address of this account to confirm."
        )

    blocking = await accounts.sole_owned_organizations(session)  # locks until commit
    if blocking:
        await session.rollback()
        raise _sole_owner(blocking)

    # Each organization learns that a member left, without who they were.
    for org_id in await accounts.organizations_of(session, user.id):
        await use_tenant(session, user_id=user.id, org_id=org_id)
        await audit.record(
            session,
            org_id=org_id,
            actor_id=None,
            action="member.account_deleted",
            resource_type="user",
            resource_id=user.id,
        )
    await use_tenant(session, user_id=user.id)

    try:
        await accounts.delete_current_user(session)
        await session.commit()
    except DBAPIError as exc:
        await session.rollback()
        log.error("account.delete_failed", user_id=str(user.id), error=type(exc.orig).__name__)
        raise ApiError(
            503,
            "account_deletion_failed",
            "Your account could not be deleted just now. Nothing was changed; "
            "please try again later.",
        ) from exc
    log.info("account.deleted", user_id=str(user.id))
