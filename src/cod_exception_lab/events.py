"""The order event: the only input the classifier receives."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class OrderStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class OrderEvent:
    """One update about one order, as a store or courier would send it.

    ``(source, event_id)`` identifies the event. Amounts are integers in the
    smallest unit of their currency, so no rounding is involved.
    """

    source: str
    event_id: str
    order_id: str
    status: OrderStatus
    occurred_at: datetime
    agreed_amount: int
    agreed_currency: str
    charged_amount: int
    charged_currency: str
    stock: int

    def __post_init__(self) -> None:
        for name in ("source", "event_id", "order_id"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} must not be empty")
        for name in ("agreed_amount", "charged_amount", "stock"):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.occurred_at.utcoffset() is None:
            raise ValueError("occurred_at must include a time zone")

    @property
    def key(self) -> tuple[str, str]:
        return (self.source, self.event_id)
