from fastapi import APIRouter

from app.api.v1 import admin, auth, demo, exports, health, tasks, users
from app.config import get_settings

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(exports.router)  # literal paths before parameter paths (/tasks/exports, then /tasks/{task_id})
api_router.include_router(tasks.router)
api_router.include_router(users.router)
api_router.include_router(admin.router)
if get_settings().environment == "local":
    api_router.include_router(demo.router)
