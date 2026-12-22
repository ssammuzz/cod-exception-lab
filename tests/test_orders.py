"""What a review can look at, and the alerts that nothing can remove."""

from datetime import timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cod_exception_lab.events import OrderStatus
from cod_exception_lab.orders import OrderSnapshot, required_reviews
from cod_exception_lab.storage import save_event
from factories import NOON, make_event


def events_of(order_id: str, statuses, hours) -> list:
    return [
        make_event(
            source=order_id,
            order_id=order_id,
            event_id=f"evt-{hour}",
            status=status,
            occurred_at=NOON + timedelta(hours=hour),
            stock=hour % 2,
        )
        for status, hour in zip(statuses, hours, strict=True)
    ]


def test_events_of_two_orders_cannot_be_mixed():
    with pytest.raises(ValueError, match="same order"):
        OrderSnapshot([make_event(), make_event(order_id="order-002")])


def test_an_order_needs_an_event():
    with pytest.raises(ValueError, match="at least one"):
        OrderSnapshot([])


def test_the_first_closing_event_wins():
    order = OrderSnapshot(
        events_of(
            "a", [OrderStatus.CONFIRMED, OrderStatus.CANCELLED, OrderStatus.IN_TRANSIT], range(3)
        )
    )
    assert order.current.status == OrderStatus.CANCELLED
    assert "change_after_close" in required_reviews(order)


@given(data=st.data(), statuses=st.lists(st.sampled_from(OrderStatus), min_size=1, max_size=5))
def test_arrival_order_does_not_matter(data, statuses):
    events = events_of("a", statuses, range(len(statuses)))
    shuffled = data.draw(st.permutations(events))
    assert OrderSnapshot(shuffled) == OrderSnapshot(events)


def test_it_finds_the_same_as_the_database(conn):
    """The evaluation does not use PostgreSQL, so both have to agree."""
    options = [OrderStatus.CONFIRMED, OrderStatus.IN_TRANSIT, OrderStatus.CANCELLED]
    for case, statuses in enumerate((a, b, c) for a in options for b in options for c in options):
        events = events_of(f"order-{case}", statuses, [2, 0, 1])
        saved = [code for event in events for code in save_event(conn, event).review]
        assert set(saved) == required_reviews(OrderSnapshot(events)), statuses
