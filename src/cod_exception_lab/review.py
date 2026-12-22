"""Decides if a person should look at an order, with rules and, optionally, a model.

The model can only add a recommendation. It cannot remove an alert of the rules, and when it
does not work the rules decide alone.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from cod_exception_lab.assistant import Consultation, Opinion
from cod_exception_lab.classifier import ExceptionCode
from cod_exception_lab.orders import Author, OrderSnapshot, required_reviews
from cod_exception_lab.text_rules import TextReason, is_plain, text_reviews


class ModelUse(StrEnum):
    OFF = "off"  # There is no model.
    NOT_NEEDED = "not_needed"  # The rules were enough, or there is nothing to interpret.
    ANSWERED = "answered"
    FAILED = "failed"  # The rules decided alone.
    OVER_LIMIT = "over_limit"  # The tokens of the day were used up. The rules decided alone.


@dataclass(frozen=True, slots=True)
class Recommendation:
    required: frozenset[ExceptionCode]
    text: frozenset[TextReason]
    model_use: ModelUse = ModelUse.OFF
    consultation: Consultation = field(default_factory=Consultation)

    @property
    def opinion(self) -> Opinion | None:
        return self.consultation.opinion

    @property
    def needs_review(self) -> bool:
        found = self.required or self.text
        return bool(found) or (self.opinion is not None and self.opinion.needs_review)

    @property
    def reasons(self) -> list[str]:
        """Without repeats, and with the ones of the rules first."""
        suggested = self.opinion.reasons if self.opinion else frozenset()
        return list(dict.fromkeys([*sorted(self.required), *sorted(self.text), *sorted(suggested)]))


def is_ambiguous(order: OrderSnapshot) -> bool:
    """Whether a model could see something that the rules did not.

    The order is open, no rule found anything, and the customer or the supplier wrote more
    than a simple confirmation.
    """
    return (
        order.closing is None
        and any(message.author != Author.STORE for message in order.messages)
        and not is_plain(order)
        and not required_reviews(order)
        and not text_reviews(order)
    )


def recommend(
    order: OrderSnapshot,
    consult: Callable[[OrderSnapshot], Consultation] | None = None,
    *,
    over_limit: bool = False,
) -> Recommendation:
    required, text = frozenset(required_reviews(order)), frozenset(text_reviews(order))
    if consult is None:
        return Recommendation(required, text)
    if not is_ambiguous(order):
        return Recommendation(required, text, ModelUse.NOT_NEEDED)
    if over_limit:
        return Recommendation(required, text, ModelUse.OVER_LIMIT)
    consultation = consult(order)
    use = ModelUse.ANSWERED if consultation.opinion else ModelUse.FAILED
    return Recommendation(required, text, use, consultation)
