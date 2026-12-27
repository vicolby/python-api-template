"""Registration of every router of the service."""

from fastapi import APIRouter

from app.core import routes as core_routes
from app.modules.greetings import routes as greetings_routes

api_router = APIRouter()
api_router.include_router(core_routes.router)
api_router.include_router(greetings_routes.router)
