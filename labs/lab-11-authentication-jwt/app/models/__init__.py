from app.models.refresh_token import RefreshToken
from app.models.task import Task
from app.models.user import User

__all__ = ["RefreshToken", "Task", "User"]  # importing this package registers every table on Base
