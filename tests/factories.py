"""Builds synthetic orders. No real order data belongs in this repository."""

import json
from datetime import UTC, date, datetime, timedelta

from cod_exception_lab.assistant import ModelError, Reply
from cod_exception_lab.events import OrderEvent, OrderStatus
from cod_exception_lab.orders import Author, Message, OrderDetails, OrderSnapshot

NOON = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


def make_event(**changes) -> OrderEvent:
    """A confirmed order with nothing wrong, except for the given changes."""
    fields = {
        "source": "demo-store",
        "event_id": "evt-001",
        "order_id": "order-001",
        "status": OrderStatus.CONFIRMED,
        "occurred_at": NOON,
        "agreed_amount": 50_000,
        "agreed_currency": "COP",
        "charged_amount": 50_000,
        "charged_currency": "COP",
        "stock": 1,
    }
    return OrderEvent(**(fields | changes))


def make_details(**changes) -> OrderDetails:
    fields = {
        "product": "Bolso cruzado",
        "variant": "negro",
        "quantity": 1,
        "address": "Calle 10 # 5-51, Cali",
        "delivery_date": date(2026, 12, 24),  # A Thursday.
    }
    return OrderDetails(**(fields | changes))


def make_order(*messages: tuple[str, str] | str, details=None, **event) -> OrderSnapshot:
    """An order with these messages. The author is the customer unless it says something else."""
    pairs = [("customer", item) if isinstance(item, str) else item for item in messages]
    return OrderSnapshot(
        [make_event(**event)],
        details or make_details(),
        [
            Message(Author(author), NOON + timedelta(minutes=number), text)
            for number, (author, text) in enumerate(pairs, 1)
        ],
    )


class SimulatedModel:
    """Stands in for a model in the tests. It says nothing about how good a real one is."""

    name = "simulated"

    def __init__(self, *answers: dict | str | ModelError) -> None:
        self.answers = list(answers)
        self.questions: list[str] = []

    def ask(self, system: str, user: str, *, retry: bool = False) -> Reply:
        self.questions.append(user)
        answer = self.answers.pop(0)
        if isinstance(answer, ModelError):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return Reply(text, input_tokens=100, output_tokens=20, seconds=0.5)


def opinion(*reasons: str, summary: str = "How things stand.") -> dict:
    return {"summary": summary, "reasons": list(reasons), "needs_review": bool(reasons)}
