from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.schemas.user import UserCreate


class UserRepository:
    """All the SQL for users. Like TaskRepository, it never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def list(self) -> list[User]:
        result = await self.session.scalars(select(User).order_by(User.id))
        return [*result]

    async def get_by_email(self, email: str) -> User | None:
        if "\x00" in email:  # PostgreSQL cannot compare text with NUL in it, and no address has one
            return None
        return await self.session.scalar(select(User).where(User.email == email))

    async def create(self, data: UserCreate, hashed_password: str) -> User:
        user = User(email=data.email, full_name=data.full_name, hashed_password=hashed_password)
        self.session.add(user)
        await self.session.flush()  # a duplicate email fails here, on the unique constraint
        return user
