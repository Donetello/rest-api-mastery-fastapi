from fastapi import APIRouter

from app.api.v1 import demo, health, tasks
from app.config import get_settings

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(tasks.router)
if get_settings().environment == "local":
    api_router.include_router(demo.router)
