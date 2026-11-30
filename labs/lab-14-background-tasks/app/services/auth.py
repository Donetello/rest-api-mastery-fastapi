"""Login, refresh and logout: the rules for handing out and taking back tokens."""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.errors import UnauthorizedError
from app.core.security import (
    DUMMY_HASH,
    access_token_lifetime,
    create_access_token,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.models.user import User
from app.repositories.refresh_tokens import RefreshTokenRepository
from app.repositories.users import UserRepository
from app.schemas.auth import TokenPair


class AuthService:
    """Works inside the request's one transaction (get_session commits it, or rolls it back)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.tokens = RefreshTokenRepository(session)

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self.users.get_by_email(email)
        # Unknown e-mail or wrong password: the same work, the same answer, so neither the
        # time nor the response tells an attacker which e-mails have an account.
        hashed = user.hashed_password if user is not None else DUMMY_HASH
        # Argon2 is slow on purpose: a worker thread keeps the event loop free meanwhile.
        password_ok = await asyncio.to_thread(verify_password, password, hashed)
        if user is None or not password_ok:
            raise UnauthorizedError("Incorrect email or password")
        pair, _ = await self.issue_pair(user)
        return pair

    async def issue_pair(self, user: User) -> tuple[TokenPair, int]:
        """A new access token and a new stored refresh token; also returns the stored row's id."""
        value, token_hash = new_refresh_token()
        expires_at = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days)
        stored = await self.tokens.add(user.id, token_hash, expires_at)
        access_token = create_access_token(user.id, user.role)  # role: information only
        pair = TokenPair(
            access_token=access_token, refresh_token=value, expires_in=access_token_lifetime()
        )
        return pair, stored.id

    async def refresh(self, value: str) -> TokenPair:
        """Rotation: a refresh token works once. A second use means it was stolen."""
        token = await self.tokens.get_by_hash(hash_refresh_token(value))
        now = datetime.now(UTC)
        if token is None:
            raise UnauthorizedError("Invalid refresh token")
        if token.revoked_at is not None:
            # Reuse: revoke every live refresh token of this user, then answer 401. Commit
            # first: the 401 makes get_session roll back, and this write must survive it.
            await self.tokens.revoke_all_for_user(token.user_id)
            await self.session.commit()
            raise UnauthorizedError("Refresh token already used; all sessions were signed out")
        if token.expires_at <= now:
            raise UnauthorizedError("Refresh token expired")
        user = await self.users.get(token.user_id)
        if user is None:  # cannot happen: deleting a user deletes its tokens
            raise UnauthorizedError("Invalid refresh token")
        pair, new_id = await self.issue_pair(user)
        token.revoked_at = now
        token.replaced_by_id = new_id
        return pair

    async def logout(self, value: str) -> None:
        token = await self.tokens.get_by_hash(hash_refresh_token(value))
        if token is None:
            raise UnauthorizedError("Invalid refresh token")
        if token.revoked_at is None:  # already revoked: nothing to do, still a success
            token.revoked_at = datetime.now(UTC)
