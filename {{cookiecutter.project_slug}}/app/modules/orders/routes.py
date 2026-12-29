"""The orders HTTP API.

A failure the service returns, or an exception it raises, is an
``ApiError``: the routes raise it, and the core's handlers answer it as a
problem, so no route maps a failure to a response.
"""

import uuid
from http import HTTPStatus

from fastapi import APIRouter
from returns.pipeline import is_successful

from app.core.problems import problem_docs
from app.modules.orders.dependencies import OrderServiceDep
from app.modules.orders.domain import DEFAULT_LIMIT
from app.modules.orders.schemas import (
    CursorQuery,
    IdempotencyKeyHeader,
    LimitQuery,
    OrderCreate,
    OrderPage,
    OrderRead,
    StatusUpdate,
)

router = APIRouter(prefix="/orders", tags=["orders"])
INVALID_REQUEST = problem_docs("The request is not valid")
UNREADABLE_BODY = problem_docs("The body of the request cannot be read")


@router.post(
    "",
    status_code=HTTPStatus.CREATED,
    responses={
        HTTPStatus.BAD_REQUEST: UNREADABLE_BODY,
        HTTPStatus.UNPROCESSABLE_CONTENT: problem_docs(
            "Unknown promo code or currency, an invalid order, or an "
            "Idempotency-Key that placed another order",
        ),
        HTTPStatus.SERVICE_UNAVAILABLE: problem_docs(
            "Exchange rates unavailable",
        ),
    },
)
async def create_order(
    request: OrderCreate,
    service: OrderServiceDep,
    idempotency_key: IdempotencyKeyHeader = None,
) -> OrderRead:
    """Place an order, answering it with its total in the customer's money.

    With an `Idempotency-Key`, repeating the request answers the same order
    and places no other.
    """
    outcome = await service.create(
        lines=[line.to_line() for line in request.lines],
        customer_currency=request.customer_currency,
        promo_code=request.promo_code,
        idempotency_key=idempotency_key,
    )
    if not is_successful(outcome):
        raise outcome.failure()
    return OrderRead.from_order(outcome.unwrap())


@router.get(
    "",
    responses={
        HTTPStatus.UNPROCESSABLE_CONTENT: problem_docs(
            "An invalid limit or cursor",
        ),
    },
)
async def list_orders(
    service: OrderServiceDep,
    limit: LimitQuery = DEFAULT_LIMIT,
    cursor: CursorQuery = None,
) -> OrderPage:
    """Answer a page of orders by id, and the cursor of the next page."""
    outcome = await service.list_page(limit=limit, cursor=cursor)
    if not is_successful(outcome):
        raise outcome.failure()
    return OrderPage.from_page(outcome.unwrap())


@router.get(
    "/{order_id}",
    responses={
        HTTPStatus.NOT_FOUND: problem_docs("No such order"),
        HTTPStatus.UNPROCESSABLE_CONTENT: INVALID_REQUEST,
    },
)
async def read_order(
    order_id: uuid.UUID,
    service: OrderServiceDep,
) -> OrderRead:
    """Answer the order."""
    outcome = await service.get(order_id)
    if not is_successful(outcome):
        raise outcome.failure()
    return OrderRead.from_order(outcome.unwrap())


@router.put(
    "/{order_id}/status",
    responses={
        HTTPStatus.BAD_REQUEST: UNREADABLE_BODY,
        HTTPStatus.NOT_FOUND: problem_docs("No such order"),
        HTTPStatus.CONFLICT: problem_docs("The status cannot change so"),
        HTTPStatus.UNPROCESSABLE_CONTENT: INVALID_REQUEST,
    },
)
async def update_order_status(
    order_id: uuid.UUID,
    request: StatusUpdate,
    service: OrderServiceDep,
) -> OrderRead:
    """Move the order to the status, if its life allows, and answer it."""
    outcome = await service.change_status(order_id, request.status)
    if not is_successful(outcome):
        raise outcome.failure()
    return OrderRead.from_order(outcome.unwrap())
