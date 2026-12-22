"""What each variant decides about every order of a set.

The variants with a model use the answers that ``run.py`` saved. They are described in
protocol.md.
"""

import json
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from cod_exception_lab.orders import Author, OrderSnapshot, required_reviews
from cod_exception_lab.review import is_ambiguous
from cod_exception_lab.text_rules import text_reviews
from dataset import load_orders

RULES, IMPROVED = "Rules", "Improved rules"


@dataclass(frozen=True, slots=True)
class Answer:
    needs_review: bool | None  # ``None`` if the model failed.
    reasons: list[str]
    summary: str
    seconds: float
    input_tokens: int
    output_tokens: int
    errors: list[str]


@dataclass(slots=True)
class Variant:
    """The decisions of each repeat. The rules always say the same, so they have only one."""

    name: str
    kind: str  # rules, hybrid, model or exploration
    model: str = ""
    repeats: list[dict[str, bool]] = field(default_factory=list)
    # The answers that this variant would have asked for, in the same repeats.
    asked: list[dict[str, Answer]] = field(default_factory=list)


@dataclass(slots=True)
class Results:
    orders: dict[str, OrderSnapshot]
    settings: list[dict]
    variants: list[Variant]
    ambiguous: set[str]
    rule_reasons: dict[str, list[str]]
    text_reasons: dict[str, list[str]]
    rule_seconds: dict[str, float]


def load_answers(files: Iterable[Path]) -> tuple[list[dict], dict[str, dict[int, dict]]]:
    """The settings, and the answers of each model by repeat and order."""
    settings: list[dict] = []
    models: dict[str, dict[int, dict]] = {}
    for file in files:
        first, *rows = map(json.loads, file.read_text("utf-8").splitlines())
        if first not in settings:
            settings.append(first)
        for row in rows:
            answers = models.setdefault(first["model"], {}).setdefault(row["repeat"], {})
            answers[row["id"]] = Answer(
                needs_review=row["needs_review"],
                reasons=row["reasons"] or [],
                summary="" if row["needs_review"] is None else _summary(row["answers"][-1]),
                seconds=row["seconds"],
                input_tokens=row["input_tokens"],
                output_tokens=row["output_tokens"],
                errors=row["errors"],
            )
    return settings, models


def _summary(text: str) -> str:
    return json.loads(text)["summary"]


def decide(data: str, files: Iterable[Path], names: Mapping[str, str]) -> Results:
    """``names`` gives the name to show for each model."""
    orders = load_orders(data)
    settings, models = load_answers(files)
    required = {order_id: required_reviews(order) for order_id, order in orders.items()}
    seconds, text = {}, {}
    for order_id, order in orders.items():
        start = time.perf_counter()
        text[order_id] = text_reviews(order)
        seconds[order_id] = time.perf_counter() - start
    rules = {order_id: bool(required[order_id]) for order_id in orders}
    improved = {order_id: rules[order_id] or bool(text[order_id]) for order_id in orders}
    ambiguous = {order_id for order_id, order in orders.items() if is_ambiguous(order)}
    open_with_text = {
        order_id
        for order_id, order in orders.items()
        if order.closing is None
        and not rules[order_id]
        and any(message.author != Author.STORE for message in order.messages)
    }

    variants = [Variant(RULES, "rules", repeats=[rules])]
    variants.append(Variant(IMPROVED, "rules", repeats=[improved]))
    kinds = [
        ("hybrid", "Rules + {}", improved, ambiguous),
        ("model", "{} only", dict.fromkeys(orders, False), set(orders)),
        ("exploration", "Original rules + {}", rules, open_with_text),
    ]
    for kind, title, base, asks in kinds:
        for model, answers in models.items():
            variant = Variant(title.format(names.get(model, model)), kind, model)
            for repeat in sorted(answers):
                asked = {order_id: answers[repeat][order_id] for order_id in sorted(asks)}
                variant.asked.append(asked)
                variant.repeats.append(
                    {
                        order_id: base[order_id]
                        or (order_id in asked and bool(asked[order_id].needs_review))
                        for order_id in orders
                    }
                )
            variants.append(variant)
    return Results(
        orders,
        settings,
        variants,
        ambiguous,
        {order_id: sorted(codes) for order_id, codes in required.items()},
        {order_id: sorted(codes) for order_id, codes in text.items()},
        seconds,
    )
