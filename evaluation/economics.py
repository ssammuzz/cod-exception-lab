"""What each variant could cost in a store, with assumptions that anybody can change.

Nothing here is a measured cost. The rates of detection come from the evaluation, with synthetic
orders, and everything in ``Assumptions`` is invented, except the price of the model, which is a
public one of December 2026. dashboard/economics.js does the same calculation, and a test
compares both.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace


@dataclass(frozen=True, slots=True)
class Assumptions:
    """Money is in US dollars, and frequencies are shares of all the orders."""

    review_minutes: float = 3.0  # Of a person, for each order with an alert.
    hour_cost: float = 10.00  # Of that person.
    failed_delivery_cost: float = 5.00  # Shipping both ways for nothing.
    return_cost: float = 8.00
    missed_to_failed: float = 0.60  # Missed exceptions that end in a failed delivery.
    missed_to_return: float = 0.20
    other_missed_cost: float = 0.0
    data_exceptions: float = 0.02  # Orders with a wrong amount, currency, stock or status.
    message_exceptions: float = 0.05  # Orders where only the messages show the problem.
    confusing_orders: float = 0.10  # Orders without problems, but with confusing messages.
    # The public price of Qwen4-35B-A3B in Qwen Cloud. docs/evaluation.md has the source.
    price_per_million_input: float = 0.06
    price_per_million_output: float = 0.36
    model_monthly_cost: float = 40.00  # To look after the model, with any number of orders.

    @property
    def review_cost(self) -> float:
        return self.review_minutes / 60 * self.hour_cost

    @property
    def missed_cost(self) -> float:
        return (
            self.missed_to_failed * self.failed_delivery_cost
            + self.missed_to_return * self.return_cost
            + self.other_missed_cost
        )


# Three invented stores, to see how much the answer depends on the assumptions.
SCENARIOS = {
    "The example": Assumptions(),
    "Few problems in the messages": Assumptions(message_exceptions=0.005),
    "Mistakes are cheap": Assumptions(failed_delivery_cost=0.80, return_cost=0.50),
}

# The four kinds of orders whose rates are measured apart.
KINDS = ("data", "message", "confusing", "normal")


@dataclass(frozen=True, slots=True)
class Rates:
    """What a variant did with each kind of order in the evaluation."""

    alerts: Mapping[str, float]  # Share of the orders of each kind with an alert.
    asked: Mapping[str, float]  # Share of them that the model was asked about.
    input_tokens: float = 0.0  # For each question.
    output_tokens: float = 0.0


@dataclass(frozen=True, slots=True)
class Cost:
    reviews: float
    missed: float
    model: float
    review_hours: float

    @property
    def total(self) -> float:
        return self.reviews + self.missed + self.model


def shares(given: Assumptions) -> dict[str, float]:
    problems = given.data_exceptions + given.message_exceptions
    normal = 1 - problems - given.confusing_orders
    if normal < -1e-9:  # The sum of the three can be a tiny bit more than 1.
        raise ValueError("the frequencies add up to more than all the orders")
    return {
        "data": given.data_exceptions,
        "message": given.message_exceptions,
        "confusing": given.confusing_orders,
        "normal": normal,
    }


def monthly_cost(rates: Rates, given: Assumptions, orders: int) -> Cost:
    kinds = shares(given)
    alerts = sum(kinds[kind] * rates.alerts[kind] for kind in KINDS)
    missed = sum(kinds[kind] * (1 - rates.alerts[kind]) for kind in ("data", "message"))
    asked = sum(kinds[kind] * rates.asked[kind] for kind in KINDS)
    question = (
        rates.input_tokens * given.price_per_million_input
        + rates.output_tokens * given.price_per_million_output
    ) / 1_000_000
    uses_model = any(rates.asked.values())
    return Cost(
        reviews=orders * alerts * given.review_cost,
        review_hours=orders * alerts * given.review_minutes / 60,
        missed=orders * missed * given.missed_cost,
        model=orders * asked * question + (given.model_monthly_cost if uses_model else 0),
    )


def break_even_orders(old: Rates, new: Rates, given: Assumptions) -> float | None:
    """The monthly orders from which the new variant is cheaper. ``None`` if it never is."""
    fixed = _saving(old, new, given, 0)
    each = _saving(old, new, given, 1_000_000) - fixed
    return max(0.0, -fixed / each * 1_000_000) if each > 0 else None


def break_even_share(old: Rates, new: Rates, given: Assumptions, orders: int) -> float | None:
    """The share of orders with a problem in the messages from which the new one is cheaper."""
    most = 1 - given.data_exceptions - given.confusing_orders
    # The saving is a line, so two of its points are enough.
    none, all_of_them = (
        _saving(old, new, replace(given, message_exceptions=share), orders) for share in (0, most)
    )
    if all_of_them <= 0 or all_of_them <= none:
        return None
    return max(0.0, -none / (all_of_them - none) * most)


def _saving(old: Rates, new: Rates, given: Assumptions, orders: int) -> float:
    return monthly_cost(old, given, orders).total - monthly_cost(new, given, orders).total
