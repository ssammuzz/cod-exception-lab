"""The projection of costs. Every amount here is invented."""

import json
import random
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import pytest

from economics import (
    KINDS,
    Assumptions,
    Rates,
    break_even_orders,
    break_even_share,
    monthly_cost,
    shares,
)

NOTHING = dict.fromkeys(KINDS, 0.0)
SCRIPT = Path(__file__).parent.parent / "dashboard" / "economics.js"

RULES = Rates(alerts=NOTHING | {"data": 1.0}, asked=NOTHING)
HYBRID = Rates(
    alerts=NOTHING | {"data": 1.0, "message": 1.0, "confusing": 0.1},
    asked=NOTHING | {"message": 1.0, "confusing": 1.0},
    input_tokens=1_000,
    output_tokens=50,
)


def test_a_cost_made_by_hand():
    assumed = Assumptions(
        price_per_million_input=1.0, price_per_million_output=10.0, model_monthly_cost=0
    )
    assert assumed.missed_cost == pytest.approx(0.6 * 5 + 0.2 * 8)
    rules = monthly_cost(RULES, assumed, 1_000)
    assert rules.reviews == pytest.approx(20 * 0.50)
    assert rules.missed == pytest.approx(50 * 4.6)
    assert rules.model == 0
    hybrid = monthly_cost(HYBRID, assumed, 1_000)
    assert hybrid.reviews == pytest.approx((20 + 50 + 10) * 0.50)
    assert hybrid.missed == 0
    assert hybrid.model == pytest.approx(150 * 0.0015)
    assert hybrid.review_hours == pytest.approx(80 * 3 / 60)


def test_the_fixed_cost_of_a_model_needs_enough_orders():
    assumed = Assumptions(
        price_per_million_input=0, price_per_million_output=0, model_monthly_cost=195.0
    )
    orders = break_even_orders(RULES, HYBRID, assumed)
    # Each 1,000 orders save 230 of missed exceptions and add 30 of reviews.
    assert orders == pytest.approx(195 / 0.2)
    below, above = (monthly_cost(HYBRID, assumed, round(orders + change)) for change in (-50, 50))
    assert below.total > monthly_cost(RULES, assumed, round(orders - 50)).total
    assert above.total < monthly_cost(RULES, assumed, round(orders + 50)).total


def test_there_is_no_break_even_if_each_order_costs_more():
    assumed = Assumptions(failed_delivery_cost=0, return_cost=0, model_monthly_cost=10)
    assert break_even_orders(RULES, HYBRID, assumed) is None
    assert break_even_share(RULES, HYBRID, assumed, 1_000) is None


def test_few_problems_in_the_messages_do_not_pay_for_a_model():
    assumed = Assumptions(
        price_per_million_input=0, price_per_million_output=0, model_monthly_cost=36.0
    )
    share = break_even_share(RULES, HYBRID, assumed, 1_000)
    # 36 of the model and 5 of false alerts, against 4.10 for each exception that it finds.
    assert share == pytest.approx(41 / 4.1 / 1_000)


def test_frequencies_cannot_be_more_than_all_the_orders():
    with pytest.raises(ValueError, match="more than all"):
        shares(Assumptions(data_exceptions=0.6, message_exceptions=0.6))


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_the_dashboard_calculates_the_same():
    generator = random.Random(0)

    def rates() -> Rates:
        alerts, asked = ({kind: generator.random() for kind in KINDS} for _ in range(2))
        return Rates(alerts, asked, generator.uniform(0, 3_000), generator.uniform(0, 100))

    cases = [
        (
            (rates(), rates()),
            Assumptions(
                review_minutes=generator.uniform(0, 10),
                hour_cost=generator.uniform(0, 30),
                data_exceptions=generator.uniform(0, 0.3),
                message_exceptions=generator.uniform(0, 0.3),
                confusing_orders=generator.uniform(0, 0.4),
                price_per_million_input=generator.uniform(0, 20),
                model_monthly_cost=generator.uniform(0, 500),
            ),
            generator.randrange(100_000),
        )
        for _ in range(200)
    ]
    code = f"""
        const e = require({json.dumps(str(SCRIPT))});
        const cases = JSON.parse(require("fs").readFileSync(0));
        console.log(JSON.stringify(cases.map(([before, after, given, orders]) => [
            e.monthlyCost(after, given, orders).total, e.breakEvenOrders(before, after, given),
            e.breakEvenShare(before, after, given, orders)])));
    """
    sent = [[asdict(old), asdict(new), asdict(assumed), n] for (old, new), assumed, n in cases]
    result = subprocess.run(
        ["node", "-e", code], input=json.dumps(sent), capture_output=True, text=True, check=True
    )
    for ((old, new), assumed, orders), (cost, *evens) in zip(
        cases, json.loads(result.stdout), strict=True
    ):
        assert cost == pytest.approx(monthly_cost(new, assumed, orders).total)
        expected = [
            break_even_orders(old, new, assumed),
            break_even_share(old, new, assumed, orders),
        ]
        for value, right in zip(evens, expected, strict=True):
            assert (value is None) == (right is None)
            if right is not None:
                assert value == pytest.approx(right, rel=1e-6, abs=1e-9)
