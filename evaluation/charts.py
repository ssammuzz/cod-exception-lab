"""Draws the charts of docs/evaluation.md as SVG files, for light and dark screens."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from html import escape
from typing import Any

from dataset import Label
from economics import Assumptions, monthly_cost
from summary import rates_of
from variants import Results

Summary = dict[str, Any]

STYLE = """
text { font: 13px system-ui, sans-serif; fill: var(--ink); }
.title { font-size: 16px; font-weight: 600; } .name { font-weight: 600; }
.soft { fill: var(--soft); } .small { font-size: 11.5px; }
.surface { fill: var(--surface); } .grid { stroke: var(--grid); }
.right { fill: var(--right); } .missed { fill: var(--missed); } .false { fill: var(--false); }
.line { stroke: var(--step-2); stroke-width: 2; }
.step-0 { fill: var(--step-0); } .step-1 { fill: var(--step-1); } .step-2 { fill: var(--step-2); }
.on-dark { fill: var(--on-dark); }
svg { --surface: #ffffff; --ink: #16201f; --soft: #5b6867; --grid: #dfe5e4; --right: #b7c3c1;
  --missed: #d4480b; --false: #2563c9; --step-0: #e4eae9; --step-1: #9db9b4; --step-2: #1c4f48;
  --on-dark: #ffffff; }
@media (prefers-color-scheme: dark) { svg { --surface: #14191b; --ink: #e8eeed; --soft: #9aa8a7;
  --grid: #2b3436; --right: #46555a; --missed: #f0703a; --false: #5b93f0; --step-0: #263033;
  --step-1: #3f6a64; --step-2: #a5d6ce; --on-dark: #14191b; } }
"""
WIDTH = 800
GROUPS = {
    "deterministic": "Numbers",
    "semantic": "Messages",
    "multiple": "Both",
    "ambiguous": "Unclear",
    "edge": "Edge cases",
    "hard_negative": "Confusing, no problem",
    "normal": "Normal",
}


def svg(height: float, description: str, parts: Sequence[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height:g}" '
        f'width="{WIDTH}" height="{height:g}" role="img" aria-label="{escape(description)}">'
        f'<style>{STYLE}</style><rect class="surface" width="{WIDTH}" height="{height:g}"/>\n'
        + "\n".join(parts)
        + "</svg>\n"
    )


def text(x: float, y: float, content: str, style: str = "", anchor: str = "start") -> str:
    return (
        f'<text x="{x:g}" y="{y:g}" class="{style}" text-anchor="{anchor}">{escape(content)}</text>'
    )


def rect(x: float, y: float, width: float, height: float, style: str) -> str:
    return f'<rect x="{x:.1f}" y="{y:g}" width="{width:.1f}" height="{height:g}" class="{style}"/>'


def _main(summary: Summary) -> list[Summary]:
    return [item for item in summary["variants"] if item["kind"] != "exploration"]


def decisions_chart(results: Results, labels: Mapping[str, Label]) -> str:
    """One bar for each order: right, missed or false alert."""
    order = sorted(
        labels, key=lambda i: (list(GROUPS).index(labels[i].group), not labels[i].needs_review, i)
    )
    left, top, gap = 20, 104, 7
    step = (WIDTH - 2 * left - gap * (len(GROUPS) - 1)) / len(order)
    places, x, previous = {}, float(left), labels[order[0]].group
    for order_id in order:
        if labels[order_id].group != previous:
            x, previous = x + gap, labels[order_id].group
        places[order_id] = x
        x += step
    parts = [
        text(left, 30, "What each variant did with the 168 orders", "title"),
        rect(left, 44, 4, 12, "right"),
        text(left + 10, 55, "Right", "soft"),
        rect(left + 60, 44, 4, 12, "missed"),
        text(left + 70, 55, "Missed exception", "soft"),
        rect(left + 190, 44, 4, 12, "false"),
        text(left + 200, 55, "False alert", "soft"),
        text(WIDTH - left, 55, "Models: the first of the three repeats", "soft", "end"),
    ]
    for number, (group, title) in enumerate(GROUPS.items()):
        first = next(i for i in order if labels[i].group == group)
        # The names of the narrow groups go in another line.
        parts.append(text(places[first], top - (22 if number % 2 else 8), title, "soft small"))
    y = top
    for variant in (item for item in results.variants if item.kind != "exploration"):
        decided = variant.repeats[0]
        wrong = [i for i in order if decided[i] != labels[i].needs_review]
        parts.append(text(left, y + 18, variant.name, "name"))
        parts.append(text(WIDTH - left, y + 18, f"{len(wrong)} mistakes", "soft", "end"))
        for order_id in order:
            is_right = order_id not in wrong
            style = "right" if is_right else "missed" if labels[order_id].needs_review else "false"
            parts.append(rect(places[order_id], y + 26, step * 0.62, 26, style))
        y += 62
    return svg(y + 14, "Right and wrong decisions of each variant, order by order.", parts)


def quality_chart(summary: Summary) -> str:
    """Recall and false alerts, with their intervals."""
    left, half, gap, top = 210, 255, 45, 74
    parts = [
        text(20, 30, "Exceptions found and false alerts", "title"),
        text(left, 56, "Exceptions found (more is better)", "soft"),
        text(left + half + gap, 56, "Orders with a false alert (less is better)", "soft"),
    ]
    bottom = top + 34 * len(_main(summary))
    for panel in (left, left + half + gap):
        for tick in (0, 0.5, 1):
            x = panel + (half - 10) * tick
            parts.append(f'<path class="grid" d="M{x:g} {top}V{bottom}"/>')
            parts.append(text(x, bottom + 18, f"{tick:.0%}", "soft small", "middle"))
    for number, item in enumerate(_main(summary)):
        y = top + 34 * number + 17
        parts.append(text(20, y + 4.5, item["name"]))
        for panel, key in (
            (left, "recall_interval"),
            (left + half + gap, "false_positive_interval"),
        ):
            value, low, high = (panel + (half - 10) * share for share in item[key])
            parts.append(f'<path class="line" d="M{low:.1f} {y:g}H{high:.1f}"/>')
            parts.append(f'<circle class="step-2" cx="{value:.1f}" cy="{y:g}" r="5"/>')
            parts.append(text(value, y - 9, f"{item[key][0]:.1%}", "small", "middle"))
    parts.append(
        text(20, bottom + 42, "Lines: 95 % intervals, choosing whole families at random.", "soft")
    )
    return svg(bottom + 58, "Recall and false positive rate of each variant.", parts)


def latency_chart(results: Results, summary: Summary) -> str:
    """How long each answer took. Every model has its own scale, because it has its own machine."""
    parts = [text(20, 30, "Seconds for each question to a model", "title")]
    y = 50
    where = {
        "qwen3.5-4b": "llama.cpp on a computer of GitHub, without a GPU",
        "qwen4-35b": "vLLM on a shared machine with a GPU",
    }
    for variant, item in zip(results.variants, summary["variants"], strict=True):
        if variant.kind != "model":
            continue
        seconds = [answer.seconds for asked in variant.asked for answer in asked.values()]
        largest = max(seconds)
        size = next(s for s in (0.1, 0.25, 0.5, 1, 2, 2.5, 5) if largest / s <= 30)
        bins = [0] * (int(largest / size) + 1)
        for value in seconds:
            bins[int(value / size)] += 1
        width, height, base = (WIDTH - 40) / len(bins), 70, y + 112
        parts.append(text(20, y + 16, item["name"].replace(" only", ""), "name"))
        parts.append(text(20, y + 34, where[variant.model], "soft"))
        use = item["use"]
        parts.append(
            text(
                WIDTH - 20,
                y + 16,
                f"median {use['median_seconds']:.1f} s, p95 {use['p95_seconds']:.1f} s, "
                f"longest {use['max_seconds']:.1f} s",
                "",
                "end",
            )
        )
        for number, count in enumerate(bins):
            tall = height * count / max(bins)
            if count:
                tall = max(tall, 1.5)
                parts.append(rect(20 + number * width, base - tall, width - 2, tall, "right"))
        parts.append(f'<path class="grid" d="M20 {base}H{WIDTH - 20}"/>')
        every = max(1, round(len(bins) / 6))
        for number in range(0, len(bins), every):
            parts.append(
                text(20 + number * width, base + 16, f"{number * size:g} s", "soft small", "middle")
                if number
                else text(20, base + 16, "0 s", "soft small")
            )
        y += 150
    parts.append(
        text(
            20,
            y + 14,
            "The machines are different, so this does not say which model is faster.",
            "soft",
        )
    )
    return svg(y + 30, "Histograms of the seconds of each model.", parts)


VOLUMES = (30, 100, 300, 1_000, 3_000, 10_000, 30_000, 100_000)
FREQUENCIES = (0.0, 0.0025, 0.005, 0.01, 0.02, 0.05, 0.1)


def cheapest_chart(summary: Summary, given: Assumptions) -> str:
    """The cheapest variant for each size of store and frequency of problems."""
    rates = {item["name"]: rates_of(item) for item in _main(summary)}
    models = [item["name"] for item in _main(summary) if item["kind"] != "rules"]

    def step(name: str) -> tuple[int, str]:
        if name == "Rules":
            return 0, "Rules"
        return (1, "Improved") if name == "Improved rules" else (2, "AI")

    left, top, width, height = 150, 118, 78, 34
    parts = [
        text(20, 30, "The cheapest variant, with invented costs", "title"),
        text(20, 52, "A projection. Only the rates of detection come from the test.", "soft"),
        text(left, top - 34, "Orders in a month", "soft"),
        text(20, top - 12, "Problems that only", "soft small"),
        text(20, top + 2, "the messages show", "soft small"),
    ]
    winners = set()
    for column, orders in enumerate(VOLUMES):
        x = left + column * width + width / 2
        parts.append(text(x, top - 12, f"{orders:,}", "", "middle"))
    for row, share in enumerate(reversed(FREQUENCIES)):
        y = top + row * height
        parts.append(text(left - 14, y + 22, f"{share * 100:g}%", "", "end"))
        assumed = replace(given, message_exceptions=share)
        for column, orders in enumerate(VOLUMES):
            costs = {
                name: monthly_cost(rate, assumed, orders).total for name, rate in rates.items()
            }
            best = min(costs, key=costs.__getitem__)
            winners.add(best)
            level, short = step(best)
            x = left + column * width
            parts.append(rect(x, y, width - 2, height - 2, f"step-{level}"))
            style = "on-dark small" if level == 2 else "small"
            parts.append(text(x + width / 2 - 1, y + 20, short, style, "middle"))
    bottom = top + height * len(FREQUENCIES)
    named = [name for name in models if name in winners]
    if named:
        parts.append(text(20, bottom + 24, f"AI is always: {', '.join(named)}.", "soft"))
    return svg(bottom + 42, "The cheapest variant for each volume and frequency.", parts)


def charts(
    results: Results, summary: Summary, labels: Mapping[str, Label]
) -> dict[str, Callable[[], str]]:
    return {
        "decisions.svg": lambda: decisions_chart(results, labels),
        "quality.svg": lambda: quality_chart(summary),
        "latency.svg": lambda: latency_chart(results, summary),
        "cheapest.svg": lambda: cheapest_chart(summary, Assumptions()),
    }
