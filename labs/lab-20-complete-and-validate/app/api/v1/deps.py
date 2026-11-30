import re
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import TaskCache
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.logging import user_id_var
from app.core.security import decode_access_token
from app.db.session import get_session
from app.models.user import User
from app.repositories.exports import ExportRepository
from app.repositories.tasks import TaskRepository
from app.repositories.users import UserRepository
from app.services.auth import AuthService
from app.services.email import EmailSender, get_email_sender
from app.services.notifications import NotificationClient

# scope="function": the commit runs before the response is sent, so a client that gets a
# 201 can rely on the row being there (the default scope would commit after the response).
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]


def get_user_repository(session: SessionDep) -> UserRepository:
    return UserRepository(session)


UserRepositoryDep = Annotated[UserRepository, Depends(get_user_repository)]


def get_auth_service(session: SessionDep) -> AuthService:
    return AuthService(session)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]


def get_notifier(request: Request) -> NotificationClient:
    return request.app.state.notifier  # made in the lifespan; tests override this function


NotifierDep = Annotated[NotificationClient, Depends(get_notifier)]


def get_redis(request: Request) -> Redis:
    return request.app.state.redis  # made in the lifespan; tests override this function


def get_cache(request: Request) -> TaskCache:
    return request.app.state.cache  # made in the lifespan; tests override this function


RedisDep = Annotated[Redis, Depends(get_redis)]
CacheDep = Annotated[TaskCache, Depends(get_cache)]

# Reads "Authorization: Bearer <token>" (401 if missing), and tells /docs where to log in.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
MAX_USER_ID = 2_147_483_647  # the largest value of the integer id column


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], users: UserRepositoryDep
) -> User:
    claims = decode_access_token(token)
    subject = claims["sub"]  # a string; we only ever sign a positive integer id
    if not re.fullmatch(r"[1-9][0-9]{0,9}", subject) or int(subject) > MAX_USER_ID:
        raise UnauthorizedError("Invalid or expired token")
    user = await users.get(int(subject))
    if user is None:  # a valid token, but the account was deleted since
        raise UnauthorizedError("Invalid or expired token")
    user_id_var.set(user.id)  # from here on every log line of this request names the user
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    # The decision comes from the user row, not from the token's role claim: a demoted admin
    # loses access at once, even while a token that still says "admin" is valid.
    if user.role != "admin":
        raise ForbiddenError("Administrator role required")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def get_task_repository(session: SessionDep, user: CurrentUser) -> TaskRepository:
    return TaskRepository(session, user.id)  # every query this repository runs is for this user


TaskRepositoryDep = Annotated[TaskRepository, Depends(get_task_repository)]


def forget_cached_tasks_after_commit(
    session: SessionDep, user: CurrentUser, cache: CacheDep
) -> None:
    """For a write: the user's cached pages go stale, but only once the change is committed.

    Forgetting before the commit would let a read in between cache the old data under the new
    version, and serve it until it expires.
    """
    session.info.setdefault("after_commit", []).append(lambda: cache.invalidate_user(user.id))


InvalidatesTasks = Depends(forget_cached_tasks_after_commit)


def get_export_repository(session: SessionDep, user: CurrentUser) -> ExportRepository:
    return ExportRepository(session, user.id)


ExportRepositoryDep = Annotated[ExportRepository, Depends(get_export_repository)]
