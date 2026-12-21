"""Builds synthetic events. No real order data belongs in this repository."""

from datetime import UTC, datetime

from cod_exception_lab.events import OrderEvent, OrderStatus


def make_event(**changes) -> OrderEvent:
    """A confirmed order with nothing wrong, except for the given changes."""
    fields = {
        "source": "demo-store",
        "event_id": "evt-001",
        "order_id": "order-001",
        "status": OrderStatus.CONFIRMED,
        "occurred_at": datetime(2026, 12, 21, 12, 0, tzinfo=UTC),
        "agreed_amount": 50_000,
        "agreed_currency": "COP",
        "charged_amount": 50_000,
        "charged_currency": "COP",
        "stock": 1,
    }
    return OrderEvent(**(fields | changes))
