"""Telling a retried order request from a different one."""

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from returns.pipeline import is_successful

from app.modules.orders.domain import confirm_retry, fingerprint
from app.modules.orders.exceptions import IdempotencyKeyReusedError
from app.modules.orders.models import Line

type Request = tuple[list[Line], str, str | None]

EURO = "EUR"
BOOK = Line(sku="book", unit_price=Decimal("19.99"), quantity=2)
PEN = Line(sku="pen", unit_price=Decimal(5), quantity=1)
DESK = Line(sku="desk", unit_price=Decimal(100), quantity=3)
NO_CODES = (None, "null", "None")
PLAIN: Request = ([BOOK], EURO, None)
DIGEST = "f40af46a370dede2f886a3ce7c5ab741f2be17f01acf7e43bc3033d3d99e3dbe"
SHA256_LENGTH = 64
MESSAGE = "The Idempotency-Key was used with a different request."

lines = st.builds(
    Line,
    sku=st.text(min_size=1),
    unit_price=st.decimals(
        min_value=Decimal("0.01"),
        max_value=Decimal("999999.99"),
        places=2,
    ),
    quantity=st.integers(min_value=1, max_value=1000),
)
requests = st.tuples(
    st.lists(lines, min_size=1, max_size=5),
    st.from_regex(r"[A-Z]{3}", fullmatch=True),
    st.none() | st.text(min_size=1),
)


def priced(price: str, quantity: int = 1, sku: str = "pen") -> Request:
    """Make a request of one line, for the sake of a changed field."""
    line = Line(sku=sku, unit_price=Decimal(price), quantity=quantity)
    return ([line], EURO, None)


def test_a_fingerprint_is_a_pinned_digest() -> None:
    """Stored fingerprints stay valid only while this format never changes."""
    assert fingerprint([BOOK, PEN, DESK], EURO, "WELCOME10") == DIGEST


@given(request=requests)
def test_a_fingerprint_is_a_sha256_that_repeats(request: Request) -> None:
    """The same request always has the same fingerprint, in hex."""
    first = fingerprint(*request)

    assert first == fingerprint(*request)
    assert len(first) == SHA256_LENGTH
    assert set(first) <= set("0123456789abcdef")


def test_a_price_spelling_is_not_a_change() -> None:
    """``5``, ``5.0`` and ``5.00`` are the same price."""
    spellings = {
        fingerprint(*priced(price)) for price in ("5", "5.0", "5.00", "5.000")
    }

    assert len(spellings) == 1


@pytest.mark.parametrize(
    "different",
    [
        ([BOOK], "USD", None),
        ([BOOK], EURO, "WELCOME10"),
        ([PEN], EURO, None),
        ([BOOK, PEN], EURO, None),
        ([PEN, BOOK], EURO, None),
        priced("19.98", quantity=2, sku="book"),
        priced("19.99", quantity=3, sku="book"),
        priced("19.99", quantity=2, sku="books"),
    ],
)
def test_a_change_is_another_fingerprint(
    different: Request,
) -> None:
    """Any field of the request, and the order of its lines, matters."""
    assert fingerprint(*different) != fingerprint(*PLAIN)


def test_no_promo_code_is_not_a_code_called_null() -> None:
    """No code and the text ``null`` or ``None`` are different requests."""
    prints = {fingerprint([BOOK], EURO, code) for code in NO_CODES}

    assert len(prints) == len(NO_CODES)


def test_a_key_may_repeat_its_request() -> None:
    """The same fingerprint is a retry."""
    assert is_successful(confirm_retry(DIGEST, DIGEST))


def test_a_key_may_not_carry_another_request() -> None:
    """Another fingerprint is a failure that tells why."""
    failure = confirm_retry(DIGEST, "other").failure()

    assert isinstance(failure, IdempotencyKeyReusedError)
    assert str(failure) == MESSAGE
