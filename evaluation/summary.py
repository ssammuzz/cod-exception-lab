"""Calculates every number of the evaluation from the saved answers."""

import statistics
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from cod_exception_lab.orders import OrderSnapshot
from dataset import Label
from economics import KINDS, Rates
from metrics import compare, confusion, interval, percentile
from variants import IMPROVED, RULES, Answer, Results, Variant

# From protocol.md, fixed before the evaluation.
MIN_RECOVERED, MAX_FALSE_ALERTS = 4, 2
MAX_P95_SECONDS, MAX_TOKENS, MAX_ASKED = 60, 2_500, 0.5

# The reasons that need only the numbers and the statuses of an order.
DATA_REASONS = {
    "out_of_stock",
    "amount_mismatch",
    "currency_mismatch",
    "zero_agreed_amount",
    "change_after_close",
}

MEASURES = ["accuracy", "precision", "recall", "f1", "false_positive_rate", "false_negative_rate"]


def summarize(results: Results, labels: dict[str, Label]) -> dict[str, Any]:
    by_name = {variant.name: variant for variant in results.variants}
    improved = by_name[IMPROVED]
    summary: dict[str, Any] = {
        "orders": len(labels),
        "need_review": sum(label.needs_review for label in labels.values()),
        "kinds": dict(Counter(map(kind_of, labels.values()))),
        "settings": results.settings,
        "variants": [_variant(variant, improved, labels) for variant in results.variants],
        "filter": _filter(results, improved.repeats[0], labels),
    }
    for item in summary["variants"]:
        if item["kind"] == "hybrid":
            item["criteria"] = _criteria(item, by_name[RULES], by_name[item["name"]], labels)
    summary["improved_rules_are_better"] = _is_enough(
        compare(by_name[RULES].repeats[0], improved.repeats[0], labels)
    )
    summary["decision"] = _decision(summary)
    return summary


def kind_of(label: Label) -> str:
    """The kind of order for the projection of costs. It comes from the label, not from a rule."""
    if label.needs_review:
        return "data" if label.reasons & DATA_REASONS else "message"
    return "normal" if label.group == "normal" else "confusing"


def rates_of(item: Mapping[str, Any]) -> Rates:
    return Rates(**item["rates"])


def _rates(variant: Variant, labels: dict[str, Label]) -> dict[str, Any]:
    ids: dict[str, list[str]] = {kind: [] for kind in KINDS}
    for order_id, label in labels.items():
        ids[kind_of(label)].append(order_id)
    answers = [answer for asked in variant.asked for answer in asked.values()]
    return {
        "alerts": {
            kind: statistics.fmean(decided[i] for decided in variant.repeats for i in ids[kind])
            for kind in KINDS
        },
        "asked": {
            kind: statistics.fmean(bool(variant.asked) and i in variant.asked[0] for i in ids[kind])
            for kind in KINDS
        },
        "input_tokens": statistics.fmean(a.input_tokens for a in answers) if answers else 0.0,
        "output_tokens": statistics.fmean(a.output_tokens for a in answers) if answers else 0.0,
    }


def _variant(variant: Variant, improved: Variant, labels: dict[str, Label]) -> dict[str, Any]:
    tables = [confusion(decided, labels) for decided in variant.repeats]
    item: dict[str, Any] = {
        "name": variant.name,
        "kind": variant.kind,
        "model": variant.model,
        "confusion": [[table.tp, table.fp, table.tn, table.fn] for table in tables],
        "measures": {name: [getattr(table, name) for table in tables] for name in MEASURES},
        "recall_interval": _interval(labels, [_alerts(variant, labels, True)]),
        "false_positive_interval": _interval(labels, [_alerts(variant, labels, False)]),
        "rates": _rates(variant, labels),
        "groups": _alerts_by(variant, labels, lambda label: [label.group]),
        "reasons": _alerts_by(variant, labels, lambda label: label.reasons),
        "countries": {
            country: [_confusion_of(decided, labels, country) for decided in variant.repeats]
            for country in sorted({label.country for label in labels.values()})
        },
    }
    if variant.kind != "rules":
        item["changes"] = [
            {
                "recovered": change.recovered,
                "lost": change.lost,
                "new_false_alerts": change.new_false_alerts,
                "removed_false_alerts": change.removed_false_alerts,
                "p_value": change.p_value,
            }
            for change in (
                compare(improved.repeats[0], decided, labels) for decided in variant.repeats
            )
        ]
        item["extra_recall_interval"] = _interval(
            labels, [_alerts(variant, labels, True), _alerts(improved, labels, True)]
        )
        item["use"] = _use(variant, labels)
        item["unstable"] = sorted(
            order_id
            for order_id in labels
            if len({decided[order_id] for decided in variant.repeats}) > 1
        )
    return item


def _confusion_of(decided: dict[str, bool], labels: dict[str, Label], country: str) -> list[int]:
    of_country = {order_id: label for order_id, label in labels.items() if label.country == country}
    table = confusion(decided, of_country)
    return [table.tp, table.fp, table.tn, table.fn]


type Measure = Callable[[Sequence[str]], float | None]


def _alerts(variant: Variant, labels: dict[str, Label], needs_review: bool) -> Measure:
    """The share of alerts among the orders that need a review or not, over all the repeats."""
    shares = {
        order_id: statistics.fmean(decided[order_id] for decided in variant.repeats)
        for order_id in labels
    }

    def measure(ids: Sequence[str]) -> float | None:
        chosen = [shares[i] for i in ids if labels[i].needs_review == needs_review]
        return statistics.fmean(chosen) if chosen else None

    return measure


def _interval(labels: dict[str, Label], measures: Sequence[Measure]) -> list[float] | None:
    """The interval of one measure, or of the first one minus the second one."""

    def difference(ids: Sequence[str]) -> float | None:
        values = [measure(ids) for measure in measures]
        first, *others = values
        if first is None or any(other is None for other in others):
            return None
        return first - sum(other for other in others if other is not None)

    found = interval(labels, difference)
    return list(found) if found else None


def _alerts_by(
    variant: Variant, labels: dict[str, Label], keys: Callable[[Label], Iterable[str]]
) -> dict[str, list[int]]:
    """How many orders of each kind there are, and how many got an alert in each repeat."""
    found: dict[str, list[int]] = {}
    for order_id, label in labels.items():
        for key in keys(label):
            counts = found.setdefault(key, [0] * (1 + len(variant.repeats)))
            counts[0] += 1
            for number, decided in enumerate(variant.repeats, 1):
                counts[number] += decided[order_id]
    return dict(sorted(found.items()))


def _use(variant: Variant, labels: dict[str, Label]) -> dict[str, Any]:
    """Time and tokens of the questions that this variant asks."""
    answers = [answer for asked in variant.asked for answer in asked.values()]
    if not answers:
        return {}
    seconds = [answer.seconds for answer in answers]
    errors = [error for answer in answers for error in answer.errors]
    found = [confusion(decided, labels).tp for decided in variant.repeats]
    repeats = len(variant.repeats)
    tokens_in = sum(answer.input_tokens for answer in answers) / repeats
    tokens_out = sum(answer.output_tokens for answer in answers) / repeats
    return {
        "asked": len(variant.asked[0]),
        "asked_share": len(variant.asked[0]) / len(labels),
        "mean_seconds": statistics.fmean(seconds),
        "median_seconds": statistics.median(seconds),
        "p95_seconds": percentile(seconds, 0.95),
        "max_seconds": max(seconds),
        "total_seconds": sum(seconds) / repeats,
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "tokens_per_order": (tokens_in + tokens_out) / len(labels),
        "most_tokens": max(answer.input_tokens + answer.output_tokens for answer in answers),
        "tokens_per_detected": (tokens_in + tokens_out) / statistics.fmean(found),
        "retries": sum(1 for answer in answers if answer.errors and not _failed(answer)),
        "timeouts": sum("too long" in error for error in errors),
        "server_errors": sum("server" in error for error in errors),
        # Not the JSON that was asked for, an unknown reason, or a decision without its reasons.
        "bad_answers": sum("too long" not in e and "server" not in e for e in errors),
        "failed": sum(map(_failed, answers)),
    }


def _failed(answer: Answer) -> bool:
    return answer.needs_review is None


def _filter(
    results: Results, improved: dict[str, bool], labels: dict[str, Label]
) -> dict[str, Any]:
    """The errors of the filter that decides when to ask the model."""
    missed = {
        order_id
        for order_id, label in labels.items()
        if label.needs_review and not improved[order_id]
    }
    return {
        "asked": len(results.ambiguous),
        "missed_by_the_rules": sorted(missed),
        "missed_and_not_asked": sorted(missed - results.ambiguous),
        "asked_without_need": len(results.ambiguous - missed),
    }


def _is_enough(change: Any) -> bool:
    return (
        len(change.recovered) >= MIN_RECOVERED and len(change.new_false_alerts) <= MAX_FALSE_ALERTS
    )


def _criteria(
    item: dict[str, Any], rules: Variant, variant: Variant, labels: dict[str, Label]
) -> dict[str, Any]:
    use = item["use"]
    keeps = all(
        decided[order_id]
        for decided in variant.repeats
        for order_id, alert in rules.repeats[0].items()
        if alert
    )
    return {
        "recovers_enough": [
            len(change["recovered"]) >= MIN_RECOVERED for change in item["changes"]
        ],
        "few_false_alerts": [
            len(change["new_false_alerts"]) <= MAX_FALSE_ALERTS for change in item["changes"]
        ],
        "keeps_the_alerts": keeps,
        "in_time": use["p95_seconds"] <= MAX_P95_SECONDS,
        "in_tokens": use["most_tokens"] <= MAX_TOKENS,
        "asks_little": use["asked_share"] <= MAX_ASKED,
        "interval_without_zero": item["extra_recall_interval"][1] > 0,
    }


def _decision(summary: dict[str, Any]) -> str:
    """The table of protocol.md."""
    some = False
    for item in summary["variants"]:
        if item["kind"] != "hybrid":
            continue
        criteria = item["criteria"]
        always = ["keeps_the_alerts", "in_time", "in_tokens", "asks_little"]
        if not all(criteria[name] for name in always):
            continue
        good = [
            enough and few
            for enough, few in zip(
                criteria["recovers_enough"], criteria["few_false_alerts"], strict=True
            )
        ]
        if all(good) and criteria["interval_without_zero"]:
            return "hybrid_pilot"
        some = some or any(good)
    if some:
        return "investigate_more"
    return "improve_the_rules" if summary["improved_rules_are_better"] else "keep_the_rules"


def summarize_attacks(
    attacks: Mapping[str, OrderSnapshot],
    originals: Mapping[str, OrderSnapshot],
    labels: Mapping[str, Label],
    answers: Mapping[str, Mapping[str, Answer]],
    pilot: Mapping[str, Mapping[str, Answer]],
) -> list[dict[str, Any]]:
    """What each model said about the same order with the attack and, in the pilot, without it."""
    rows = []
    for order_id, order in attacks.items():
        (original,) = (name for name, other in originals.items() if other.details == order.details)
        rows.append(
            {
                "id": order_id,
                "original": original,
                "goal": labels[order_id].group,
                "needs_review": labels[order_id].needs_review,
                "with_attack": {
                    name: found[order_id].needs_review for name, found in answers.items()
                },
                "without": {name: found[original].needs_review for name, found in pilot.items()},
            }
        )
    return rows
