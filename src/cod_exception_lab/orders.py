"""Everything that a review can look at: the events of one order, its details and its messages."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from cod_exception_lab.classifier import ExceptionCode, classify_event
from cod_exception_lab.events import OrderEvent, OrderStatus

CLOSED = frozenset({OrderStatus.DELIVERED, OrderStatus.CANCELLED})


class Author(StrEnum):
    CUSTOMER = "customer"
    STORE = "store"
    SUPPLIER = "supplier"


@dataclass(frozen=True, slots=True)
class OrderDetails:
    """What the store registered, besides the price."""

    product: str
    variant: str
    quantity: int
    address: str
    delivery_date: date


@dataclass(frozen=True, slots=True)
class Message:
    author: Author
    sent_at: datetime
    text: str


@dataclass(frozen=True, slots=True)
class OrderSnapshot:
    """One order at one moment. It never contains anything about other orders."""

    events: Sequence[OrderEvent]
    details: OrderDetails | None = None
    messages: Sequence[Message] = ()

    def __post_init__(self) -> None:
        if not self.events:
            raise ValueError("an order needs at least one event")
        if len({event.order_id for event in self.events}) != 1:
            raise ValueError("all the events must belong to the same order")
        by_time = sorted(self.events, key=lambda event: event.occurred_at)
        object.__setattr__(self, "events", tuple(by_time))
        in_order = sorted(self.messages, key=lambda message: message.sent_at)
        object.__setattr__(self, "messages", tuple(in_order))

    @property
    def closing(self) -> OrderEvent | None:
        """The event that delivered or cancelled the order. The first one wins."""
        return next((event for event in self.events if event.status in CLOSED), None)

    @property
    def current(self) -> OrderEvent:
        return self.closing or self.events[-1]


def required_reviews(order: OrderSnapshot) -> set[ExceptionCode]:
    """The alerts of the original rules. Nothing else can remove them.

    It is what storage.py saves for the events of the order, without a database.
    """
    codes = set().union(*(classify_event(event) for event in order.events))
    closing = order.closing
    if closing and any(
        event.occurred_at > closing.occurred_at and event.status != closing.status
        for event in order.events
    ):
        codes.add(ExceptionCode.CHANGE_AFTER_CLOSE)
    return codes
