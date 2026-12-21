"""Events and orders in PostgreSQL. The IDs match the table in docs/rules.md."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from itertools import permutations, product
from threading import Barrier
from time import monotonic, sleep

import pytest

from cod_exception_lab.classifier import EventConflictError, ExceptionCode
from cod_exception_lab.events import OrderStatus
from cod_exception_lab.storage import create_tables, get_events, get_order, save_event
from factories import make_event


def at(hour: int, status: OrderStatus, **changes):
    """An event of the same order, with its own id."""
    return make_event(
        event_id=f"evt-{hour}-{status}",
        occurred_at=datetime(2026, 12, 21, hour, tzinfo=UTC),
        status=status,
        **changes,
    )


CONFIRMED = at(9, OrderStatus.CONFIRMED)
IN_TRANSIT = at(10, OrderStatus.IN_TRANSIT)
DELIVERED = at(11, OrderStatus.DELIVERED)


def status(conn):
    return get_order(conn, "order-001").status


def test_event_and_order_are_saved(conn):
    saved = save_event(conn, make_event(stock=0))
    assert saved.review == [ExceptionCode.OUT_OF_STOCK]
    assert status(conn) == OrderStatus.CONFIRMED
    [event] = get_events(conn, "order-001")
    assert (event["event_id"], event["review"]) == ("evt-001", ["out_of_stock"])


def test_f02_repeated_event_returns_the_first_result(conn):
    first = save_event(conn, make_event(charged_amount=0))
    again = save_event(conn, make_event(charged_amount=0))
    assert (first.repeated, again.repeated) == (False, True)
    assert again.review == first.review == [ExceptionCode.AMOUNT_MISMATCH]
    assert len(get_events(conn, "order-001")) == 1


def test_f02_same_moment_in_another_time_zone_is_a_repeat(conn):
    event = make_event()
    bolivia = event.occurred_at.astimezone(timezone(timedelta(hours=-4)))
    save_event(conn, event)
    assert save_event(conn, make_event(occurred_at=bolivia)).repeated


@pytest.mark.parametrize(
    "change",
    [{"charged_amount": 55_000}, {"order_id": "order-002"}, {"status": OrderStatus.CANCELLED}],
    ids=lambda change: next(iter(change)),
)
def test_f03_conflict_saves_nothing(conn, change):
    save_event(conn, make_event())
    with pytest.raises(EventConflictError):
        save_event(conn, make_event(**change))
    assert status(conn) == OrderStatus.CONFIRMED
    assert get_order(conn, "order-002") is None
    assert len(get_events(conn, "order-001")) == 1


def test_f07_late_update_does_not_move_a_delivered_order(conn):
    save_event(conn, DELIVERED)
    assert save_event(conn, IN_TRANSIT).review == []
    assert status(conn) == OrderStatus.DELIVERED


def test_f27_late_cancellation_closes_the_order_and_needs_review(conn):
    save_event(conn, IN_TRANSIT)
    saved = save_event(conn, at(9, OrderStatus.CANCELLED))
    assert saved.review == [ExceptionCode.CHANGE_AFTER_CLOSE]
    assert status(conn) == OrderStatus.CANCELLED


def test_arrival_order_does_not_change_the_result(conn):
    """Try every sequence of three statuses, arriving in every order."""
    closing = {OrderStatus.DELIVERED, OrderStatus.CANCELLED}
    for case, statuses in enumerate(product(OrderStatus, repeat=3)):
        closes = [status for status in statuses if status in closing]
        final = closes[0] if closes else statuses[-1]
        after = statuses[statuses.index(final) :] if closes else [final]
        needs_review = set(after) != {final}

        for number, hours in enumerate(permutations(range(3))):
            order_id = f"order-{case}-{number}"
            events = [
                at(hour, statuses[hour], order_id=order_id, source=order_id) for hour in hours
            ]
            reviews = [save_event(conn, event).review for event in events]
            assert get_order(conn, order_id).status == final, (statuses, hours)
            assert any(reviews) == needs_review, (statuses, hours)


@pytest.mark.parametrize("closed", [OrderStatus.CANCELLED, OrderStatus.DELIVERED])
def test_f10_change_after_close_needs_review(conn, closed):
    save_event(conn, at(9, closed))
    saved = save_event(conn, IN_TRANSIT)
    assert saved.review == [ExceptionCode.CHANGE_AFTER_CLOSE]
    assert status(conn) == closed


def test_second_delivery_notice_is_not_a_change(conn):
    save_event(conn, DELIVERED)
    assert save_event(conn, at(12, OrderStatus.DELIVERED)).review == []


def test_same_event_from_two_connections_is_saved_once(connect):
    first, second, observer = connect(), connect(), connect()
    with ThreadPoolExecutor() as pool:
        with first.transaction():
            assert not save_event(first, make_event()).repeated
            waiting = pool.submit(save_event, second, make_event())
            wait_until_blocked(observer, second.info.backend_pid)
        # The first connection has committed, so the second one continues.
        assert waiting.result(timeout=5).repeated
    assert len(get_events(observer, "order-001")) == 1


def test_many_copies_at_once_are_saved_once(connect):
    connections = [connect() for _ in range(8)]
    together = Barrier(len(connections))

    def send(conn):
        together.wait()
        return save_event(conn, make_event())

    with ThreadPoolExecutor(len(connections)) as pool:
        results = list(pool.map(send, connections))
    assert sorted(result.repeated for result in results) == [False] + [True] * 7
    assert len(get_events(connections[0], "order-001")) == 1


def test_different_events_at_once_keep_the_newest_status(connect):
    connections = [connect() for _ in range(3)]
    together = Barrier(len(connections))

    def send(conn, event):
        together.wait()
        save_event(conn, event)

    for number in range(20):
        order = {"order_id": f"order-{number}", "source": f"store-{number}"}
        events = [
            at(9, OrderStatus.CONFIRMED, **order),
            at(10, OrderStatus.IN_TRANSIT, **order),
            at(11, OrderStatus.DELIVERED, **order),
        ]
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(send, connections, events))
        saved = get_order(connections[0], order["order_id"])
        assert saved.status == OrderStatus.DELIVERED


def test_tables_can_be_created_again(conn):
    save_event(conn, make_event())
    create_tables(conn)
    assert status(conn) == OrderStatus.CONFIRMED


def wait_until_blocked(observer, pid):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        [blockers] = observer.execute("SELECT pg_blocking_pids(%s)", (pid,)).fetchone()
        if blockers:
            return
        sleep(0.01)
    pytest.fail("the second connection did not wait")
