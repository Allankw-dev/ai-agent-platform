from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.user import AccountDeletion, UserRead
from app.services import accounts as account_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=UserRead)
async def read_me(user: CurrentUser) -> UserRead:
    """The signed-in user's profile. Creates it on first sign-in."""
    return UserRead.model_validate(user)


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        409: {"description": "The person is the only owner of an organization (`sole_owner`)."},
        422: {"description": "The address typed is not this account's (`confirmation_mismatch`)."},
    },
)
async def delete_me(body: AccountDeletion, user: CurrentUser, session: SessionDep) -> Response:
    """Delete the signed-in person's account and their sign-in, for good.

    The organizations they belonged to keep what was made in them, without their name.
    """
    await account_service.delete_account(session, user, body.confirm_email)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
