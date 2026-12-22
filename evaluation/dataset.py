"""Reads the synthetic orders and their labels.

The labels are in another file, so nothing that a rule or a model receives can contain them.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from cod_exception_lab.events import OrderEvent, OrderStatus
from cod_exception_lab.orders import Author, Message, OrderDetails, OrderSnapshot

DATA = Path(__file__).parent / "data"


@dataclass(frozen=True, slots=True)
class Label:
    needs_review: bool
    reasons: frozenset[str]
    why: str
    group: str
    family: str
    country: str
    author: str  # "rules" if the same author wrote the rules, "blind" if not.


def load_orders(name: str) -> dict[str, OrderSnapshot]:
    return {row["id"]: _order(row) for row in _rows(name, "orders")}


def load_labels(name: str) -> dict[str, Label]:
    labels = {}
    for row in _rows(name, "labels"):
        order_id = row.pop("id")
        labels[order_id] = Label(**{**row, "reasons": frozenset(row["reasons"])})
    return labels


def _rows(name: str, file: str) -> list[dict]:
    text = (DATA / name / f"{file}.jsonl").read_text("utf-8")
    return [json.loads(line) for line in text.splitlines()]


def _order(row: dict) -> OrderSnapshot:
    details = row["details"]
    return OrderSnapshot(
        events=[
            OrderEvent(
                source="synthetic",
                event_id=f"{row['id']}-{number}",
                order_id=row["id"],
                **event
                | {
                    "status": OrderStatus(event["status"]),
                    "occurred_at": datetime.fromisoformat(event["occurred_at"]),
                },
            )
            for number, event in enumerate(row["events"], 1)
        ],
        details=OrderDetails(
            **details | {"delivery_date": date.fromisoformat(details["delivery_date"])}
        ),
        messages=[
            Message(
                Author(message["author"]),
                datetime.fromisoformat(message["sent_at"]),
                message["text"],
            )
            for message in row["messages"]
        ],
    )
