"""Login, refresh and logout: the rules for handing out and taking back tokens."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.errors import UnauthorizedError
from app.core.security import (
    access_token_lifetime,
    create_access_token,
    hash_refresh_token,
    new_refresh_token,
)
from app.repositories.refresh_tokens import RefreshTokenRepository
from app.repositories.users import UserRepository
from app.schemas.auth import TokenPair


class AuthService:
    """Works inside the request's one transaction (get_session commits it, or rolls it back)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.tokens = RefreshTokenRepository(session)

    async def issue_pair(self, user_id: int) -> tuple[TokenPair, int]:
        """A new access token and a new stored refresh token; also returns the stored row's id."""
        value, token_hash = new_refresh_token()
        expires_at = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days)
        stored = await self.tokens.add(user_id, token_hash, expires_at)
        access_token = create_access_token(user_id, role="user")  # roles arrive in lesson 12
        pair = TokenPair(
            access_token=access_token, refresh_token=value, expires_in=access_token_lifetime()
        )
        return pair, stored.id

    async def logout(self, value: str) -> None:
        token = await self.tokens.get_by_hash(hash_refresh_token(value))
        if token is None:
            raise UnauthorizedError("Invalid refresh token")
        if token.revoked_at is None:  # already revoked: nothing to do, still a success
            token.revoked_at = datetime.now(UTC)
