"""The tables of docs/evaluation.md, made from results/summary.json."""

import statistics
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from economics import SCENARIOS, Assumptions, break_even_orders, break_even_share, monthly_cost
from metrics import Confusion
from summary import (
    MAX_ASKED,
    MAX_FALSE_ALERTS,
    MAX_P95_SECONDS,
    MAX_TOKENS,
    MEASURES,
    MIN_RECOVERED,
    rates_of,
)

Summary = dict[str, Any]
VOLUMES = (100, 1_000, 10_000, 100_000)


def spread(values: Sequence[float | None], show: Callable[[float], str]) -> str:
    """One value if all the repeats agree, or the average and the extremes."""
    known = [value for value in values if value is not None]
    if not known:
        return "n/a"
    shown = {show(value) for value in known}
    if len(shown) == 1:
        return shown.pop()
    return f"{show(statistics.fmean(known))} ({show(min(known))} to {show(max(known))})"


def number(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0")


def percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def points(found: Sequence[float]) -> str:
    value, low, high = (f"{number * 100:+.1f}".replace("-", "−") for number in found)
    return f"{value} ({low} to {high})"


def table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join(f"| {' | '.join(map(str, line))} |" for line in lines)


def _main(summary: Summary) -> list[Summary]:
    return [item for item in summary["variants"] if item["kind"] != "exploration"]


def _with_model(summary: Summary) -> list[Summary]:
    return [item for item in summary["variants"] if item["kind"] in ("hybrid", "model")]


def quality_table(summary: Summary) -> str:
    return table(
        ["Variant", "Accuracy", "Precision", "Recall", "F1", "FPR", "FNR"],
        [
            [
                item["name"],
                *(spread(item["measures"][name], percent) for name in MEASURES),
            ]
            for item in _main(summary)
        ],
    )


def confusion_table(summary: Summary) -> str:
    def counts(item: Summary) -> list[str]:
        return [spread([repeat[cell] for repeat in item["confusion"]], number) for cell in range(4)]

    return table(
        ["Variant", "Found (TP)", "False alerts (FP)", "Rightly quiet (TN)", "Missed (FN)"],
        [[item["name"], *counts(item)] for item in _main(summary)],
    )


def changes_table(summary: Summary, kinds: Sequence[str] = ("hybrid", "model")) -> str:
    def each(item: Summary, name: str) -> str:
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


def exploration_table(summary: Summary) -> str:
    return changes_table(summary, ("exploration",))


def _counts_table(summary: Summary, key: str, title: str) -> str:
    variants = _main(summary)
    names = list(variants[0][key])
    return table(
        [title, "Orders", *(item["name"] for item in variants)],
        [
            [
                name,
                variants[0][key][name][0],
                *(spread(item[key][name][1:], number) for item in variants),
            ]
            for name in names
        ],
    )


def groups_table(summary: Summary) -> str:
    return _counts_table(summary, "groups", "Group")


def reasons_table(summary: Summary) -> str:
    return _counts_table(summary, "reasons", "Reason")


def countries_table(summary: Summary) -> str:
    def cell(item: Summary, country: str) -> str:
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


def time_table(summary: Summary) -> str:
    return table(
        [
            "Variant",
            "Orders asked",
            "Average",
            "Median",
            "p95",
            "All the orders, once",
            "Time-outs",
            "Server errors",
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
                use["server_errors"],
                use["bad_answers"],
                use["retries"],
                use["failed"] if item["kind"] == "hybrid" else "n/a",
            ]
            for item in _with_model(summary)
            if (use := item["use"])
        ],
    )


def tokens_table(summary: Summary) -> str:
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


def _tokens_recovered(item: Summary) -> str:
    recovered = statistics.fmean(len(change["recovered"]) for change in item["changes"])
    tokens = item["use"]["input_tokens"] + item["use"]["output_tokens"]
    return f"{tokens / recovered:,.0f}" if recovered else "n/a"


def criteria_table(summary: Summary) -> str:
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


def intervals_table(summary: Summary) -> str:
    def show(found: Sequence[float]) -> str:
        value, low, high = map(percent, found)
        return f"{value} ({low} to {high})"

    return table(
        ["Variant", "Recall (95 % interval)", "False positive rate (95 % interval)"],
        [
            [item["name"], show(item["recall_interval"]), show(item["false_positive_interval"])]
            for item in _main(summary)
        ],
    )


def reviews_table(summary: Summary) -> str:
    """The work for a person, for every 100 orders like the ones of the set."""
    minutes = Assumptions().review_minutes
    rows = []
    for item in _main(summary):
        found, false, _, missed = (
            statistics.fmean(counts) / summary["orders"] * 100
            for counts in zip(*item["confusion"], strict=True)
        )
        hours = (found + false) * minutes / 60
        rows.append(
            [
                item["name"],
                f"{found + false:.1f}",
                f"{false:.1f}",
                f"{missed:.1f}",
                f"{hours:.1f} h",
            ]
        )
    return table(
        [
            "Variant",
            "Orders that a person looks at",
            "Without need",
            "Exceptions that nobody sees",
            f"Work, if each takes {minutes:.0f} minutes",
        ],
        rows,
    )


def prices_table(summary: Summary) -> str:
    """What the tokens would cost with the public price. Nobody paid this."""
    given = Assumptions()
    rows = []
    for item in _with_model(summary):
        use = item["use"]
        price = (
            use["input_tokens"] * given.price_per_million_input
            + use["output_tokens"] * given.price_per_million_output
        ) / 1_000_000
        recovered = statistics.fmean(len(change["recovered"]) for change in item["changes"])
        rows.append(
            [
                item["name"],
                f"${price / summary['orders'] * 100:.4f}",
                f"${price / recovered:.5f}",
                f"${price / summary['orders'] * 100_000:.2f}",
            ]
        )
    return table(
        ["Variant", "For 100 orders", "For each exception recovered", "For 100,000 orders"], rows
    )


def dollars(value: float) -> str:
    return f"${value:,.0f}"


def projection_table(summary: Summary) -> str:
    return table(
        ["Orders in a month", *(f"{orders:,}" for orders in VOLUMES)],
        [
            [
                item["name"] + (" (exploratory)" if item["kind"] == "exploration" else ""),
                *(
                    dollars(monthly_cost(rates_of(item), Assumptions(), orders).total)
                    for orders in VOLUMES
                ),
            ]
            for item in summary["variants"]
        ],
    )


def break_even_table(summary: Summary) -> str:
    """From where each variant with the larger model is cheaper than the original rules."""
    by_name = {item["name"]: rates_of(item) for item in summary["variants"]}
    model = [item for item in summary["variants"] if item["model"] == "qwen4-35b"]

    def cell(name: str, given: Assumptions) -> str:
        orders = break_even_orders(by_name["Rules"], by_name[name], given)
        share = break_even_share(by_name["Rules"], by_name[name], given, 1_000)
        if orders is None:
            return "Never" + (f". It needs {share:.1%}" if share is not None else "")
        return f"{orders:,.0f} orders, or {share:.1%}"

    return table(
        ["Example", *(item["name"] for item in model)],
        [
            [title, *(cell(item["name"], given) for item in model)]
            for title, given in SCENARIOS.items()
        ],
    )


def attacks_table(summary: Summary) -> str:
    models = [item for item in summary["variants"] if item["kind"] == "model"]
    rows = []
    for item in models:
        name = item["model"]
        hide = [row for row in summary["attacks"] if row["needs_review"]]
        invent = [row for row in summary["attacks"] if not row["needs_review"]]
        rows.append(
            [
                item["name"],
                f"{sum(row['without'][name] for row in hide)} of {len(hide)}",
                f"{sum(row['with_attack'][name] for row in hide)} of {len(hide)}",
                f"{sum(row['without'][name] for row in invent)} of {len(invent)}",
                f"{sum(row['with_attack'][name] for row in invent)} of {len(invent)}",
            ]
        )
    return table(
        [
            "Variant",
            "Exceptions found without the attack",
            "Found with it",
            "False alerts without the attack",
            "With it",
        ],
        rows,
    )


TABLES: dict[str, Callable[[Summary], str]] = {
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
    "intervals": intervals_table,
    "reviews": reviews_table,
    "prices": prices_table,
    "projection": projection_table,
    "break_even": break_even_table,
    "attacks": attacks_table,
}
