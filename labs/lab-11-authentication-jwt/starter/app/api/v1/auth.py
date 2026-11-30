import asyncio

from fastapi import APIRouter
from sqlalchemy.exc import IntegrityError

from app.api.v1.deps import AuthServiceDep, UserRepositoryDep
from app.core.errors import ConflictError
from app.core.security import hash_password
from app.models.user import User
from app.schemas.auth import RefreshRequest, TokenPair
from app.schemas.user import UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", status_code=201, response_model=UserRead)
async def register(users: UserRepositoryDep, body: UserCreate) -> User:
    hashed_password = await asyncio.to_thread(hash_password, body.password)  # slow on purpose
    try:
        return await users.create(body, hashed_password)
    except IntegrityError:  # the only constraint a new user can break is the unique email
        raise ConflictError("Email already registered") from None


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshRequest, auth: AuthServiceDep) -> TokenPair:
    return await auth.refresh(body.refresh_token)


@router.post("/logout", status_code=204)
async def logout(body: RefreshRequest, auth: AuthServiceDep) -> None:
    await auth.logout(body.refresh_token)
