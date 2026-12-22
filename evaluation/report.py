"""Calculates every number of the evaluation from the saved answers.

    python evaluation/report.py            # writes results/summary.json and the tables
    python evaluation/report.py --check    # fails if they are not up to date

The tables go inside docs/evaluation.md, between comments, so nobody copies numbers by hand.
"""

import argparse
import json
import re
import statistics
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from metrics import Confusion, compare, confusion, interval, percentile
from variants import IMPROVED, RULES, Answer, Results, Variant, decide

from dataset import Label, load_labels

FOLDER = Path(__file__).parent
DOCUMENT = FOLDER.parent / "docs" / "evaluation.md"
MODELS = {"qwen3.5-4b": "Qwen3.5-4B", "qwen4-35b": "Swift-Qwen4-35B"}
# From protocol.md, fixed before the evaluation.
MIN_RECOVERED, MAX_FALSE_ALERTS = 4, 2
MAX_P95_SECONDS, MAX_TOKENS, MAX_ASKED = 60, 2_500, 0.5

MEASURES = ["accuracy", "precision", "recall", "f1", "false_positive_rate", "false_negative_rate"]


def summarize(results: Results, labels: dict[str, Label]) -> dict[str, Any]:
    by_name = {variant.name: variant for variant in results.variants}
    improved = by_name[IMPROVED]
    summary: dict[str, Any] = {
        "orders": len(labels),
        "need_review": sum(label.needs_review for label in labels.values()),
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
    return [round(value, 4) for value in found] if found else None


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
        "bad_answers": sum("answer" in error and "server" not in error for error in errors),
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


# --- Tables


def spread(values: Sequence[float | None], show: Callable[[float], str]) -> str:
    """One value if all the repeats agree, or the average and the extremes."""
    known = [value for value in values if value is not None]
    if not known:
        return "n/a"
    shown = {show(value) for value in known}
    if len(shown) == 1:
        return shown.pop()
    return f"{show(statistics.fmean(known))} ({show(min(known))} to {show(max(known))})"


def percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def points(found: Sequence[float]) -> str:
    value, low, high = (f"{number * 100:+.1f}".replace("-", "−") for number in found)
    return f"{value} ({low} to {high})"


def table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join(f"| {' | '.join(map(str, line))} |" for line in lines)


def _main(summary: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in summary["variants"] if item["kind"] != "exploration"]


def _with_model(summary: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in summary["variants"] if item["kind"] in ("hybrid", "model")]


def quality_table(summary: dict[str, Any]) -> str:
    return table(
        ["Variant", "Accuracy", "Precision", "Recall", "F1", "False positive rate"],
        [
            [
                item["name"],
                *(
                    spread(item["measures"][name], percent)
                    for name in ("accuracy", "precision", "recall", "f1", "false_positive_rate")
                ),
            ]
            for item in _main(summary)
        ],
    )


def confusion_table(summary: dict[str, Any]) -> str:
    def counts(item: dict[str, Any]) -> list[str]:
        return [
            spread([repeat[cell] for repeat in item["confusion"]], lambda value: f"{value:.4g}")
            for cell in range(4)
        ]

    return table(
        ["Variant", "Found (TP)", "False alerts (FP)", "Rightly quiet (TN)", "Missed (FN)"],
        [[item["name"], *counts(item)] for item in _main(summary)],
    )


def changes_table(summary: dict[str, Any], kinds: Sequence[str] = ("hybrid", "model")) -> str:
    def each(item: dict[str, Any], name: str) -> str:
        return ", ".join(str(len(change[name])) for change in item["changes"])

    return table(
        [
            "Against the improved rules",
            "Exceptions recovered",
            "Lost",
            "New false alerts",
            "Removed",
            "Points of recall (95 % interval)",
            "p",
        ],
        [
            [
                item["name"],
                *(
                    each(item, name)
                    for name in ("recovered", "lost", "new_false_alerts", "removed_false_alerts")
                ),
                points(item["extra_recall_interval"]),
                ", ".join(f"{change['p_value']:.2g}" for change in item["changes"]),
            ]
            for item in summary["variants"]
            if item["kind"] in kinds
        ],
    )


def exploration_table(summary: dict[str, Any]) -> str:
    return changes_table(summary, ("exploration",))


def _counts_table(summary: dict[str, Any], key: str, title: str) -> str:
    variants = _main(summary)
    names = list(variants[0][key])
    return table(
        [title, "Orders", *(item["name"] for item in variants)],
        [
            [
                name,
                variants[0][key][name][0],
                *(spread(item[key][name][1:], lambda value: f"{value:.3g}") for item in variants),
            ]
            for name in names
        ],
    )


def groups_table(summary: dict[str, Any]) -> str:
    return _counts_table(summary, "groups", "Group")


def reasons_table(summary: dict[str, Any]) -> str:
    return _counts_table(summary, "reasons", "Reason")


def countries_table(summary: dict[str, Any]) -> str:
    def cell(item: dict[str, Any], country: str) -> str:
        tables = [Confusion(*counts) for counts in item["countries"][country]]
        recall = spread([each.recall for each in tables], lambda value: f"{value * 100:.0f}%")
        false = spread(
            [each.false_positive_rate for each in tables], lambda value: f"{value * 100:.0f}%"
        )
        return f"{recall} / {false}"

    countries = list(_main(summary)[0]["countries"])
    return table(
        ["Variant, recall / false positive rate", *countries],
        [
            [item["name"], *(cell(item, country) for country in countries)]
            for item in _main(summary)
        ],
    )


def time_table(summary: dict[str, Any]) -> str:
    return table(
        [
            "Variant",
            "Orders asked",
            "Average",
            "Median",
            "p95",
            "All the orders, once",
            "Time-outs",
            "Bad answers",
            "Retried",
            "Decided by the rules after a failure",
        ],
        [
            [
                item["name"],
                f"{use['asked']} ({percent(use['asked_share'])})",
                f"{use['mean_seconds']:.1f} s",
                f"{use['median_seconds']:.1f} s",
                f"{use['p95_seconds']:.1f} s",
                f"{use['total_seconds'] / 60:.1f} min",
                use["timeouts"],
                use["bad_answers"],
                use["retries"],
                use["failed"] if item["kind"] == "hybrid" else "n/a",
            ]
            for item in _with_model(summary)
            if (use := item["use"])
        ],
    )


def tokens_table(summary: dict[str, Any]) -> str:
    return table(
        [
            "Variant",
            "Tokens in",
            "Tokens out",
            "For each order of the set",
            "For each exception found",
            "For each exception recovered",
        ],
        [
            [
                item["name"],
                f"{use['input_tokens']:,.0f}",
                f"{use['output_tokens']:,.0f}",
                f"{use['tokens_per_order']:,.0f}",
                f"{use['tokens_per_detected']:,.0f}",
                _tokens_recovered(item),
            ]
            for item in _with_model(summary)
            if (use := item["use"])
        ],
    )


def _tokens_recovered(item: dict[str, Any]) -> str:
    recovered = statistics.fmean(len(change["recovered"]) for change in item["changes"])
    tokens = item["use"]["input_tokens"] + item["use"]["output_tokens"]
    return f"{tokens / recovered:,.0f}" if recovered else "n/a"


def criteria_table(summary: dict[str, Any]) -> str:
    hybrids = [item for item in summary["variants"] if item["kind"] == "hybrid"]

    def mark(value: bool | list[bool]) -> str:
        if isinstance(value, list):
            return "Yes" if all(value) else "No" if not any(value) else "Not always"
        return "Yes" if value else "No"

    rows = {
        "recovers_enough": f"Finds at least {MIN_RECOVERED} exceptions more",
        "few_false_alerts": f"Adds at most {MAX_FALSE_ALERTS} false alerts",
        "keeps_the_alerts": "Keeps every alert of the original rules",
        "in_time": f"p95 of at most {MAX_P95_SECONDS} s",
        "in_tokens": f"At most {MAX_TOKENS:,} tokens for one order",
        "asks_little": f"Asks about at most {MAX_ASKED:.0%} of the orders",
        "interval_without_zero": "The interval of the extra recall does not include 0",
    }
    return table(
        ["Condition, in the three repeats", *(item["name"] for item in hybrids)],
        [
            [text, *(mark(item["criteria"][name]) for item in hybrids)]
            for name, text in rows.items()
        ],
    )


TABLES: dict[str, Callable[[dict[str, Any]], str]] = {
    "quality": quality_table,
    "confusion": confusion_table,
    "changes": changes_table,
    "exploration": exploration_table,
    "groups": groups_table,
    "reasons": reasons_table,
    "countries": countries_table,
    "time": time_table,
    "tokens": tokens_table,
    "criteria": criteria_table,
}


def fill(document: str, summary: dict[str, Any]) -> str:
    """Put each table between its comments."""

    def put(found: re.Match[str]) -> str:
        name = found[1]
        return f"<!-- table: {name} -->\n{TABLES[name](summary)}\n<!-- end -->"

    return re.sub(r"<!-- table: (\w+) -->\n.*?<!-- end -->", put, document, flags=re.S)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="evaluation")
    parser.add_argument("--answers", type=Path, nargs="+")
    parser.add_argument("--print", action="store_true", help="show the tables and write nothing")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = args.answers or sorted((FOLDER / "results").glob("*/answers.jsonl"))
    summary = summarize(decide(args.data, files, MODELS), load_labels(args.data))
    if args.print:
        for name, make in TABLES.items():
            print(f"\n## {name}\n\n{make(summary)}")
        print("\nfilter:", summary["filter"], "\ndecision:", summary["decision"])
        return
    outputs = {
        FOLDER / "results" / "summary.json": json.dumps(_rounded(summary), indent=1) + "\n",
        DOCUMENT: fill(DOCUMENT.read_text("utf-8"), summary),
    }
    for path, text in outputs.items():
        if args.check and path.read_text("utf-8") != text:
            sys.exit(f"{path} is not up to date. Run python evaluation/report.py")
        if not args.check:
            path.write_text(text, "utf-8")


def _rounded(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_rounded(item) for item in value]
    return value


if __name__ == "__main__":
    main()
