"""A route that sets a security header of its own, for the header tests."""

from fastapi import APIRouter
from starlette.responses import Response

router = APIRouter()


@router.get("/framed")
def framed() -> Response:
    """Answer a page that sets a security header of its own."""
    return Response("framed", headers={"X-Frame-Options": "SAMEORIGIN"})
