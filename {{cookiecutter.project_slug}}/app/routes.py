"""Registration of every router of the service.

The API is versioned in its path: the routers of the modules are served
under ``/v1``. The health routes stay at ``/health``, since a platform probes
them and they are not part of the API a caller depends on.
"""

from typing import Final

from fastapi import APIRouter

from app.core import routes as core_routes
from app.modules.orders import routes as orders_routes

API_V1_PREFIX: Final = "/v1"

v1_router = APIRouter(prefix=API_V1_PREFIX)
v1_router.include_router(orders_routes.router)

api_router = APIRouter()
api_router.include_router(core_routes.router)
api_router.include_router(v1_router)
