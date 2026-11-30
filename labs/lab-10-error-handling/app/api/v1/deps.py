from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.repositories.tasks import TaskRepository
from app.repositories.users import UserRepository

# scope="function": the commit runs before the response is sent, so a client that gets a
# 201 can rely on the row being there (the default scope would commit after the response).
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]


def get_task_repository(session: SessionDep) -> TaskRepository:
    return TaskRepository(session)


TaskRepositoryDep = Annotated[TaskRepository, Depends(get_task_repository)]


def get_user_repository(session: SessionDep) -> UserRepository:
    return UserRepository(session)


UserRepositoryDep = Annotated[UserRepository, Depends(get_user_repository)]
