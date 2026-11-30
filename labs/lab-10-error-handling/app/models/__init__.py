from app.models.task import Task
from app.models.user import User

__all__ = ["Task", "User"]  # importing this package registers every table on Base
