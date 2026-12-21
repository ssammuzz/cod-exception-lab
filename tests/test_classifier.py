"""Expected behaviour of the classifier, written before the implementation.

Each test is marked ``pending`` while its function raises NotImplementedError.
Once the function exists, pytest reports the test as failed until the marker
is removed, so a finished test cannot stay hidden.
"""

import pytest

from cod_exception_lab.classifier import (
    EventConflictError,
    ExceptionCode,
    classify_event,
    deduplicate,
)
from factories import make_event

pending = pytest.mark.xfail(
    raises=NotImplementedError,
    strict=True,
    reason="not implemented yet: remove @pending once it is",
)


@pending
def test_f01_matching_order_needs_no_review():
    assert classify_event(make_event()) == set()


@pending
def test_f05_confirmed_order_without_stock():
    assert classify_event(make_event(stock=0)) == {ExceptionCode.OUT_OF_STOCK}


@pending
def test_f06_charge_differs_from_agreed_amount():
    event = make_event(agreed_amount=50_000, charged_amount=55_000)
    assert classify_event(event) == {ExceptionCode.AMOUNT_MISMATCH}


@pending
def test_f11_unexpected_currency():
    event = make_event(charged_currency="PEN")
    assert classify_event(event) == {ExceptionCode.CURRENCY_MISMATCH}


@pending
def test_f02_repeated_event_is_kept_once():
    assert deduplicate([make_event(), make_event()]) == [make_event()]


@pending
def test_f03_same_key_with_other_content_is_a_conflict():
    with pytest.raises(EventConflictError):
        deduplicate([make_event(), make_event(charged_amount=55_000)])
