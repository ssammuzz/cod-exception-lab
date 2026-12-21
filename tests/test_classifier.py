"""Expected behaviour of the rules in docs/rules.md. The IDs match its table."""

import pytest

from cod_exception_lab.classifier import (
    EventConflictError,
    ExceptionCode,
    classify_event,
    deduplicate,
)
from cod_exception_lab.events import OrderStatus
from factories import make_event


def test_f01_matching_order_needs_no_review():
    assert classify_event(make_event()) == set()


def test_f05_confirmed_order_without_stock():
    assert classify_event(make_event(stock=0)) == {ExceptionCode.OUT_OF_STOCK}


def test_f06_charge_differs_from_agreed_amount():
    event = make_event(agreed_amount=50_000, charged_amount=55_000)
    assert classify_event(event) == {ExceptionCode.AMOUNT_MISMATCH}


def test_f11_unexpected_currency():
    event = make_event(charged_currency="PEN")
    assert classify_event(event) == {ExceptionCode.CURRENCY_MISMATCH}


def test_f13_stock_only_matters_for_confirmed_orders():
    event = make_event(status=OrderStatus.DELIVERED, stock=0)
    assert classify_event(event) == set()


def test_f14_charging_less_than_agreed_also_needs_review():
    event = make_event(agreed_amount=50_000, charged_amount=45_000)
    assert classify_event(event) == {ExceptionCode.AMOUNT_MISMATCH}


def test_f15_amounts_are_not_compared_across_currencies():
    event = make_event(charged_currency="PEN", charged_amount=45)
    assert classify_event(event) == {ExceptionCode.CURRENCY_MISMATCH}


def test_f16_one_event_can_break_two_rules():
    event = make_event(stock=0, charged_amount=55_000)
    assert classify_event(event) == {
        ExceptionCode.OUT_OF_STOCK,
        ExceptionCode.AMOUNT_MISMATCH,
    }


ZERO = ExceptionCode.ZERO_AGREED_AMOUNT
AMOUNT = ExceptionCode.AMOUNT_MISMATCH
CURRENCY = ExceptionCode.CURRENCY_MISMATCH


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        pytest.param({"charged_amount": 0}, {ZERO}, id="f19_nothing_charged"),
        pytest.param({}, {ZERO, AMOUNT}, id="f20_something_charged"),
        pytest.param({"charged_currency": "PEN"}, {ZERO, CURRENCY}, id="f21_other_currency"),
        pytest.param(
            {"charged_amount": 0, "charged_currency": "PEN"},
            {ZERO, CURRENCY},
            id="f22_both_zero_in_other_currency",
        ),
        pytest.param(
            {"agreed_amount": 50_000, "charged_amount": 0},
            {AMOUNT},
            id="f23_only_charge_is_zero",
        ),
        pytest.param({"agreed_amount": 1, "charged_amount": 1}, set(), id="f24_smallest_price"),
        pytest.param(
            {"charged_amount": 0, "stock": 0},
            {ZERO, ExceptionCode.OUT_OF_STOCK},
            id="f25_no_stock",
        ),
        pytest.param(
            {"charged_amount": 0, "status": OrderStatus.CANCELLED},
            {ZERO},
            id="f26_cancelled",
        ),
    ],
)
def test_zero_agreed_amount(changes, expected):
    event = make_event(**({"agreed_amount": 0} | changes))
    assert classify_event(event) == expected


def test_f02_repeated_event_is_kept_once():
    assert deduplicate([make_event(), make_event()]) == [make_event()]


def test_f03_same_key_with_other_content_is_a_conflict():
    with pytest.raises(EventConflictError):
        deduplicate([make_event(), make_event(charged_amount=55_000)])


def test_f17_same_event_id_from_two_sources_is_not_a_repeat():
    events = [make_event(source="store-a"), make_event(source="store-b")]
    assert deduplicate(events) == events


def test_f18_first_arrivals_keep_their_order():
    first, second = make_event(event_id="2"), make_event(event_id="1")
    assert deduplicate([first, second, first]) == [first, second]
