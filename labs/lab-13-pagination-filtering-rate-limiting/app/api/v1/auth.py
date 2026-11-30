import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError

from app.api.v1.deps import AuthServiceDep, UserRepositoryDep
from app.config import get_settings
from app.core.errors import ConflictError
from app.core.rate_limit import rate_limit
from app.core.security import hash_password
from app.models.user import User
from app.schemas.auth import RefreshRequest, TokenPair
from app.schemas.user import UserCreate, UserRead

settings = get_settings()
# Counts every attempt, right password or wrong: that is what slows guessing down.
login_limit = rate_limit(
    "login", settings.rate_limit_login, settings.rate_limit_window_seconds, "ip"
)
router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", status_code=201, response_model=UserRead)
async def register(users: UserRepositoryDep, body: UserCreate) -> User:
    hashed_password = await asyncio.to_thread(hash_password, body.password)  # slow on purpose
    try:
        return await users.create(body, hashed_password)
    except IntegrityError:  # the only constraint a new user can break is the unique email
        raise ConflictError("Email already registered") from None


@router.post("/login", response_model=TokenPair, dependencies=[Depends(login_limit)])
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], auth: AuthServiceDep
) -> TokenPair:
    # The OAuth2 password flow calls the field "username"; it carries the e-mail address.
    return await auth.login(form.username.strip().lower(), form.password)


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshRequest, auth: AuthServiceDep) -> TokenPair:
    return await auth.refresh(body.refresh_token)


@router.post("/logout", status_code=204)
async def logout(body: RefreshRequest, auth: AuthServiceDep) -> None:
    await auth.logout(body.refresh_token)
