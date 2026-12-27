"""Registration of every router of the service."""

from fastapi import APIRouter

from app.core import routes as core_routes
from app.modules.notes import routes as notes_routes

api_router = APIRouter()
api_router.include_router(core_routes.router)
api_router.include_router(notes_routes.router)
