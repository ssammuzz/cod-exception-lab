"""Rules-only classifier. The rules are described in docs/rules.md."""

from collections.abc import Iterable
from enum import StrEnum

from cod_exception_lab.events import OrderEvent, OrderStatus


class ExceptionCode(StrEnum):
    OUT_OF_STOCK = "out_of_stock"
    AMOUNT_MISMATCH = "amount_mismatch"
    CURRENCY_MISMATCH = "currency_mismatch"
    ZERO_AGREED_AMOUNT = "zero_agreed_amount"
    # Needs the saved order, so storage.py adds it.
    CHANGE_AFTER_CLOSE = "change_after_close"


class EventConflictError(Exception):
    """The same event key arrived twice with different content."""


def classify_event(event: OrderEvent) -> set[ExceptionCode]:
    """Return every reason the event needs human review.

    An empty set means that no review is needed.
    """
    codes = set()
    if event.status == OrderStatus.CONFIRMED and event.stock == 0:
        codes.add(ExceptionCode.OUT_OF_STOCK)
    if event.agreed_amount == 0:
        codes.add(ExceptionCode.ZERO_AGREED_AMOUNT)
    if event.agreed_currency != event.charged_currency:
        # Amounts in different currencies cannot be compared.
        codes.add(ExceptionCode.CURRENCY_MISMATCH)
    elif event.agreed_amount != event.charged_amount:
        codes.add(ExceptionCode.AMOUNT_MISMATCH)
    return codes


def deduplicate(events: Iterable[OrderEvent]) -> list[OrderEvent]:
    """Keep the first copy of each event, in arrival order.

    Raise ``EventConflictError`` if a key repeats with different content.
    """
    seen: dict[tuple[str, str], OrderEvent] = {}
    for event in events:
        first = seen.setdefault(event.key, event)
        if first != event:
            raise EventConflictError(
                f"{event.key} arrived twice with different content"
            )
    return list(seen.values())
