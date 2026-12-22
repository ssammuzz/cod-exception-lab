"""Everything that the dashboard shows, in one file that works without a server."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from cod_exception_lab.assistant import money
from cod_exception_lab.orders import OrderSnapshot
from dataset import Label
from economics import SCENARIOS, Assumptions
from summary import kind_of
from variants import Results

RESULTS = Path(__file__).parent / "results"


def dashboard_data(
    results: Results, summary: dict[str, Any], labels: Mapping[str, Label], version: str
) -> str:
    data = {
        "version": version,
        "summary": summary,
        "orders": [
            _order(order_id, order, labels[order_id], results)
            for order_id, order in results.orders.items()
        ],
        "seconds": {
            variant.model: [
                round(answer.seconds, 2) for asked in variant.asked for answer in asked.values()
            ]
            for variant in results.variants
            if variant.kind == "model"
        },
        "speed": _read("rules/speed.json"),
        "demo": _read("demo/recording.json"),
        "assumptions": {name: _fields(given) for name, given in SCENARIOS.items()},
    }
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return (
        f"// Written by evaluation/report.py. All the orders are invented.\nconst LAB = {text};\n"
    )


def _read(name: str) -> Any:
    return json.loads((RESULTS / name).read_text("utf-8"))


def _fields(given: Assumptions) -> dict[str, float]:
    return {name: getattr(given, name) for name in Assumptions.__dataclass_fields__}


def _order(order_id: str, order: OrderSnapshot, label: Label, results: Results) -> dict[str, Any]:
    details = order.details
    assert details
    return {
        "id": order_id,
        "country": label.country,
        "product": details.product,
        "variant": details.variant,
        "quantity": details.quantity,
        "address": details.address,
        "delivery": f"{details.delivery_date:%a} {details.delivery_date}",
        "events": [
            {
                "status": event.status,
                "at": f"{event.occurred_at:%Y-%m-%d %H:%M}",
                "agreed": money(event.agreed_amount, event.agreed_currency),
                "charge": money(event.charged_amount, event.charged_currency),
                "stock": event.stock,
            }
            for event in order.events
        ],
        "messages": [
            {
                "from": message.author,
                "at": f"{message.sent_at:%Y-%m-%d %H:%M}",
                "text": message.text,
            }
            for message in order.messages
        ],
        "expected": {
            "needs_review": label.needs_review,
            "reasons": sorted(label.reasons),
            "why": label.why,
            "group": label.group,
            "kind": kind_of(label),
        },
        "rules": results.rule_reasons[order_id],
        "text_rules": results.text_reasons[order_id],
        "asked": order_id in results.ambiguous,
        "models": {
            variant.model: [
                {
                    "needs_review": answers[order_id].needs_review,
                    "reasons": answers[order_id].reasons,
                    "summary": answers[order_id].summary,
                    "seconds": round(answers[order_id].seconds, 1),
                }
                for answers in variant.asked
            ]
            for variant in results.variants
            if variant.kind == "model"
        },
        "decisions": [[decided[order_id] for decided in v.repeats] for v in results.variants],
    }
