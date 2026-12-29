"""Cursors: what a page hands out, and what the next request hands back."""

import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st
from returns.pipeline import is_successful

from app.modules.orders.domain import decode_cursor, encode_cursor
from app.modules.orders.exceptions import InvalidCursorError

ORDER_ID = uuid.UUID("01968f3e-1c2a-7b3d-8e4f-5a6b7c8d9e0f")
CURSOR = "AZaPPhwqez2OT1prfI2eDw"
TALL_ID = uuid.UUID("fbffffff-ffff-ffff-ffff-ffffffffffff")
TALL_CURSOR = "-____________________w"
STANDARD_ALPHABET = "+/////////////////////w"
CURSOR_LENGTH = 22
URL_SAFE = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_",
)


def test_a_cursor_is_the_id_in_base64() -> None:
    """The format is a contract: clients hold the cursors they were given."""
    assert encode_cursor(ORDER_ID) == CURSOR


def test_a_cursor_is_read_back_to_its_order_id() -> None:
    """Reading is the opposite of writing."""
    assert decode_cursor(CURSOR).unwrap() == ORDER_ID


def test_the_url_safe_alphabet_is_used_both_ways() -> None:
    """``-`` and ``_`` stand for the ``+`` and ``/`` of standard base64."""
    assert encode_cursor(TALL_ID) == TALL_CURSOR
    assert decode_cursor(TALL_CURSOR).unwrap() == TALL_ID


@given(order_id=st.uuids())
def test_every_order_id_survives_its_cursor(order_id: uuid.UUID) -> None:
    """Whatever the id, decoding what was encoded gives it back."""
    assert decode_cursor(encode_cursor(order_id)).unwrap() == order_id


@given(order_id=st.uuids())
def test_a_cursor_needs_no_escaping(order_id: uuid.UUID) -> None:
    """No padding, no ``+``, ``/`` or ``=``: it goes in a query as it is."""
    cursor = encode_cursor(order_id)

    assert len(cursor) == CURSOR_LENGTH
    assert set(cursor) <= URL_SAFE


@given(cursor=st.text())
def test_any_text_is_a_cursor_or_a_failure(cursor: str) -> None:
    """A caller may send anything, and only what we wrote is accepted."""
    outcome = decode_cursor(cursor)

    if is_successful(outcome):
        assert encode_cursor(outcome.unwrap()) == cursor
    else:
        assert isinstance(outcome.failure(), InvalidCursorError)


@pytest.mark.parametrize(
    "cursor",
    [
        "",
        "not a cursor",
        CURSOR[:-1],
        f"{CURSOR}A",
        f"{CURSOR}==",
        STANDARD_ALPHABET,
        "AZaPPhwqez2OT1prfI2eDx",
        "é" * CURSOR_LENGTH,
        "A" * CURSOR_LENGTH * CURSOR_LENGTH,
    ],
)
def test_text_that_is_not_a_cursor_is_refused(cursor: str) -> None:
    """Cut, padded, standard-alphabet and non-canonical text are failures."""
    failure = decode_cursor(cursor).failure()

    assert isinstance(failure, InvalidCursorError)
    assert str(failure) == "The cursor is not valid."
