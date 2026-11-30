import asyncio
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError

from app.api.v1.deps import AuthServiceDep, EmailSenderDep, UserRepositoryDep
from app.config import get_settings
from app.core.errors import ConflictError, problem_responses
from app.core.rate_limit import rate_limit
from app.core.security import hash_password
from app.models.user import User
from app.schemas.auth import RefreshRequest, TokenPair
from app.schemas.user import UserCreate, UserRead
from app.services.email import send_welcome_email

settings = get_settings()
login_limit = rate_limit(  # counts every attempt, right password or wrong
    "login",
    settings.rate_limit_login,
    settings.rate_limit_window_seconds,
    "ip",
    store_down="closed",
)
router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/register",
    status_code=201,
    response_model=UserRead,
    summary="Create an account",
    response_description="The account was created.",
    responses=problem_responses(409, 422),
)
async def register_user(
    users: UserRepositoryDep, body: UserCreate, background: BackgroundTasks, sender: EmailSenderDep
) -> User:
    hashed_password = await asyncio.to_thread(hash_password, body.password)  # slow on purpose
    try:
        user = await users.create(body, hashed_password)
    except IntegrityError:  # the only constraint a new user can break is the unique email
        raise ConflictError("Email already registered") from None
    # Runs after the response, and so after the commit: the account exists when the e-mail goes.
    background.add_task(send_welcome_email, sender, user.email, user.full_name)
    return user


@router.post(
    "/login",
    response_model=TokenPair,
    dependencies=[Depends(login_limit)],
    summary="Exchange email and password for a token pair",
    description="The form field is called `username` because the OAuth2 password flow says so; "
    "send the e-mail address in it.",
    response_description="A fresh access and refresh token.",
    responses=problem_responses(401, 422, 429),
)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], auth: AuthServiceDep
) -> TokenPair:
    # The OAuth2 password flow calls the field "username"; it carries the e-mail address.
    return await auth.login(form.username.strip().lower(), form.password)


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary="Trade a refresh token for a new pair (the old refresh token stops working)",
    response_description="A new access and refresh token.",
    responses=problem_responses(401, 422),
)
async def refresh_tokens(body: RefreshRequest, auth: AuthServiceDep) -> TokenPair:
    return await auth.refresh(body.refresh_token)


@router.post(
    "/logout",
    status_code=204,
    summary="Revoke a refresh token",
    response_description="The refresh token is revoked. No body.",
    responses=problem_responses(401, 422),
)
async def logout(body: RefreshRequest, auth: AuthServiceDep) -> None:
    await auth.logout(body.refresh_token)
