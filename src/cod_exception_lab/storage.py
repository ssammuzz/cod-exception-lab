"""Saves events and order statuses in PostgreSQL.

Saving is safe when an event arrives twice, late, or at the same time as others.
The decisions are explained in docs/storage.md.
"""

from dataclasses import astuple, dataclass, fields
from datetime import datetime
from importlib.resources import files

from psycopg import Connection
from psycopg.rows import class_row, dict_row

from cod_exception_lab.classifier import (
    EventConflictError,
    ExceptionCode,
    classify_event,
)
from cod_exception_lab.events import OrderEvent, OrderStatus

CLOSED = {OrderStatus.DELIVERED, OrderStatus.CANCELLED}

_COLUMNS = ", ".join(field.name for field in fields(OrderEvent))
_PLACEHOLDERS = ", ".join(["%s"] * len(fields(OrderEvent)))


@dataclass(frozen=True, slots=True)
class Order:
    order_id: str
    status: OrderStatus
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class SavedEvent:
    review: list[ExceptionCode]
    repeated: bool


def create_tables(conn: Connection) -> None:
    """Create the tables if they do not exist."""
    schema = files("cod_exception_lab").joinpath("schema.sql").read_text("utf-8")
    with conn.transaction():
        # Two processes starting together would fail creating the same table.
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('cod_exception_lab'))")
        conn.execute(schema)


def save_event(conn: Connection, event: OrderEvent) -> SavedEvent:
    """Save the event and update its order, both or neither.

    A repeated event changes nothing and returns the first result. Raise
    ``EventConflictError`` if its key was used with different content.
    """
    with conn.transaction():
        order = _lock_order(conn, event)
        review = classify_event(event)
        if _changes_after_close(conn, order, event):
            review.add(ExceptionCode.CHANGE_AFTER_CLOSE)

        inserted = conn.execute(
            f"INSERT INTO events ({_COLUMNS}, review) VALUES ({_PLACEHOLDERS}, %s)"
            " ON CONFLICT DO NOTHING",
            (*astuple(event), sorted(review)),
        )
        if inserted.rowcount == 0:
            return _first_result(conn, event)

        if _sets_status(order, event):
            conn.execute(
                "UPDATE orders SET status = %s, updated_at = %s WHERE order_id = %s",
                (event.status, event.occurred_at, event.order_id),
            )
        return SavedEvent(sorted(review), repeated=False)


def get_order(conn: Connection, order_id: str) -> Order | None:
    with conn.cursor(row_factory=class_row(_order)) as cursor:
        cursor.execute("SELECT * FROM orders WHERE order_id = %s", (order_id,))
        return cursor.fetchone()


def get_events(conn: Connection, order_id: str) -> list[dict]:
    """The events of an order, in the order they happened."""
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT source, event_id, status, occurred_at, review FROM events"
            " WHERE order_id = %s ORDER BY occurred_at, received_at, source, event_id",
            (order_id,),
        )
        return cursor.fetchall()


def _sets_status(order: Order, event: OrderEvent) -> bool:
    """The first closing event wins. Until there is one, the newest event does."""
    if order.status in CLOSED:
        return event.status in CLOSED and event.occurred_at < order.updated_at
    return event.status in CLOSED or event.occurred_at > order.updated_at


def _changes_after_close(conn: Connection, order: Order, event: OrderEvent) -> bool:
    """Whether the order was closed and something else happened later.

    The closing event can be the one already saved or, if it is late, this one.
    """
    if (
        order.status in CLOSED
        and event.occurred_at > order.updated_at
        and event.status != order.status
    ):
        return True
    if event.status not in CLOSED:
        return False
    [later_change] = conn.execute(
        "SELECT EXISTS (SELECT FROM events"
        " WHERE order_id = %s AND occurred_at > %s AND status <> %s)",
        (event.order_id, event.occurred_at, event.status),
    ).fetchone()
    return later_change


def _lock_order(conn: Connection, event: OrderEvent) -> Order:
    """Return the order, created if needed, and keep others from changing it."""
    conn.execute(
        "INSERT INTO orders (order_id, status, updated_at) VALUES (%s, %s, %s)"
        " ON CONFLICT DO NOTHING",
        (event.order_id, event.status, event.occurred_at),
    )
    with conn.cursor(row_factory=class_row(_order)) as cursor:
        cursor.execute(
            "SELECT * FROM orders WHERE order_id = %s FOR UPDATE", (event.order_id,)
        )
        return cursor.fetchone()


def _first_result(conn: Connection, event: OrderEvent) -> SavedEvent:
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            f"SELECT {_COLUMNS}, review FROM events WHERE source = %s AND event_id = %s",
            event.key,
        )
        row = cursor.fetchone()
    review = [ExceptionCode(code) for code in row.pop("review")]
    if OrderEvent(**row | {"status": OrderStatus(row["status"])}) != event:
        raise EventConflictError(f"{event.key} was already used with other content")
    return SavedEvent(review, repeated=True)


def _order(order_id: str, status: str, updated_at: datetime) -> Order:
    return Order(order_id, OrderStatus(status), updated_at)
