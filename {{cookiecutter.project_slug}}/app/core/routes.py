"""Service-wide routes that belong to no module."""

from fastapi import APIRouter

from app.core.schemas import HealthRead

router = APIRouter(tags=["core"])


@router.get("/health")
def health() -> HealthRead:
    """Answer that the service is up."""
    return HealthRead(status="ok")
