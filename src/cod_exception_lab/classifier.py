"""Rules-only classifier. The rules are described in docs/rules.md."""

from collections.abc import Iterable
from enum import StrEnum

from cod_exception_lab.events import OrderEvent


class ExceptionCode(StrEnum):
    OUT_OF_STOCK = "out_of_stock"
    AMOUNT_MISMATCH = "amount_mismatch"
    CURRENCY_MISMATCH = "currency_mismatch"


class EventConflictError(Exception):
    """The same event key arrived twice with different content."""


def classify_event(event: OrderEvent) -> set[ExceptionCode]:
    """Return every reason the event needs human review.

    An empty set means that no review is needed.
    """
    raise NotImplementedError


def deduplicate(events: Iterable[OrderEvent]) -> list[OrderEvent]:
    """Keep the first copy of each event, in arrival order.

    Raise ``EventConflictError`` if a key repeats with different content.
    """
    raise NotImplementedError
