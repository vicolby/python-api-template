"""The orders HTTP API."""

import uuid
from http import HTTPStatus

from fastapi import APIRouter, HTTPException
from returns.pipeline import is_successful

from app.modules.orders.dependencies import OrderServiceDep
from app.modules.orders.exceptions import (
    InvalidTransitionError,
    OrderNotFoundError,
)
from app.modules.orders.schemas import OrderCreate, OrderRead, StatusUpdate
from app.services.rates import RatesUnavailableError, UnknownCurrencyError

router = APIRouter(prefix="/orders", tags=["orders"])


def described(description: str) -> dict[str, str]:
    """Describe a response in the OpenAPI document."""
    return {"description": description}


def failure_response(
    failure: OrderNotFoundError | InvalidTransitionError,
) -> HTTPException:
    """Map a failure of the service to its HTTP error."""
    match failure:
        case OrderNotFoundError():
            return HTTPException(HTTPStatus.NOT_FOUND, str(failure))
        case InvalidTransitionError():
            return HTTPException(HTTPStatus.CONFLICT, str(failure))


@router.post(
    "",
    status_code=HTTPStatus.CREATED,
    responses={
        HTTPStatus.UNPROCESSABLE_CONTENT: described(
            "Unknown promo code or currency",
        ),
        HTTPStatus.BAD_GATEWAY: described("Exchange rates unavailable"),
    },
)
async def create_order(
    request: OrderCreate,
    service: OrderServiceDep,
) -> OrderRead:
    """Place an order, answering it with its total in the customer's money."""
    try:
        outcome = await service.create(
            lines=[line.to_line() for line in request.lines],
            customer_currency=request.customer_currency,
            promo_code=request.promo_code,
        )
    except UnknownCurrencyError as error:
        raise HTTPException(
            HTTPStatus.UNPROCESSABLE_CONTENT,
            f"Unknown currency: {error}",
        ) from error
    except RatesUnavailableError as error:
        raise HTTPException(
            HTTPStatus.BAD_GATEWAY,
            "Exchange rates are unavailable",
        ) from error
    if not is_successful(outcome):
        raise HTTPException(
            HTTPStatus.UNPROCESSABLE_CONTENT,
            str(outcome.failure()),
        )
    return OrderRead.from_order(outcome.unwrap())


@router.get(
    "/{order_id}",
    responses={HTTPStatus.NOT_FOUND: described("No such order")},
)
async def read_order(
    order_id: uuid.UUID,
    service: OrderServiceDep,
) -> OrderRead:
    """Answer the order."""
    outcome = await service.get(order_id)
    if not is_successful(outcome):
        raise failure_response(outcome.failure())
    return OrderRead.from_order(outcome.unwrap())


@router.put(
    "/{order_id}/status",
    responses={
        HTTPStatus.NOT_FOUND: described("No such order"),
        HTTPStatus.CONFLICT: described("The status cannot change so"),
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
        raise failure_response(outcome.failure())
    return OrderRead.from_order(outcome.unwrap())
