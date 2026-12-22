"""Compares what each variant decided with the labels.

A positive is an order that needs a review. With an empty denominator the result is ``None``,
not 0.
"""

import math
import random
import statistics
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from dataset import Label

Decisions = Mapping[str, bool]
Interval = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Confusion:
    tp: int
    fp: int
    tn: int
    fn: int

    @property
    def accuracy(self) -> float | None:
        return _share(self.tp + self.tn, self.tp + self.fp + self.tn + self.fn)

    @property
    def precision(self) -> float | None:
        return _share(self.tp, self.tp + self.fp)

    @property
    def recall(self) -> float | None:
        return _share(self.tp, self.tp + self.fn)

    @property
    def f1(self) -> float | None:
        return _share(2 * self.tp, 2 * self.tp + self.fp + self.fn)

    @property
    def false_positive_rate(self) -> float | None:
        return _share(self.fp, self.fp + self.tn)

    @property
    def false_negative_rate(self) -> float | None:
        return _share(self.fn, self.fn + self.tp)


def _share(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def confusion(decided: Decisions, labels: Mapping[str, Label]) -> Confusion:
    pairs = [(decided[order_id], label.needs_review) for order_id, label in labels.items()]
    return Confusion(
        tp=pairs.count((True, True)),
        fp=pairs.count((True, False)),
        tn=pairs.count((False, False)),
        fn=pairs.count((False, True)),
    )


@dataclass(frozen=True, slots=True)
class Comparison:
    """What a variant changes over another one, order by order."""

    recovered: list[str]  # Exceptions that only the new one finds.
    lost: list[str]  # Exceptions that only the old one finds.
    new_false_alerts: list[str]
    removed_false_alerts: list[str]

    @property
    def p_value(self) -> float:
        """Exact McNemar test: could the changes in being right be a coin toss?"""
        better = len(self.recovered) + len(self.removed_false_alerts)
        worse = len(self.lost) + len(self.new_false_alerts)
        total = better + worse
        if not total:
            return 1.0
        tail = sum(math.comb(total, k) for k in range(min(better, worse) + 1)) / 2**total
        return min(1.0, 2 * tail)


def compare(old: Decisions, new: Decisions, labels: Mapping[str, Label]) -> Comparison:
    changed = [order_id for order_id in labels if old[order_id] != new[order_id]]
    bad = [order_id for order_id in changed if labels[order_id].needs_review]
    good = [order_id for order_id in changed if not labels[order_id].needs_review]
    return Comparison(
        recovered=[order_id for order_id in bad if new[order_id]],
        lost=[order_id for order_id in bad if old[order_id]],
        new_false_alerts=[order_id for order_id in good if new[order_id]],
        removed_false_alerts=[order_id for order_id in good if old[order_id]],
    )


def interval(
    labels: Mapping[str, Label],
    measure: Callable[[Sequence[str]], float | None],
    samples: int = 5_000,
) -> Interval | None:
    """A value with its 95 % interval, choosing whole families at random again and again.

    The orders of one family look like each other, so they are not independent.
    """
    families: dict[str, list[str]] = {}
    for order_id, label in labels.items():
        families.setdefault(label.family, []).append(order_id)
    groups = list(families.values())
    value = measure(list(labels))
    if value is None:
        return None
    generator = random.Random(0)
    values = []
    for _ in range(samples):
        chosen = generator.choices(groups, k=len(groups))
        sample = measure([order_id for group in chosen for order_id in group])
        if sample is not None:
            values.append(sample)
    values.sort()
    return value, values[int(len(values) * 0.025)], values[int(len(values) * 0.975)]


def rate(
    decided: Decisions, labels: Mapping[str, Label], needs_review: bool
) -> Callable[[Sequence[str]], float | None]:
    """The share of alerts among the orders that need a review, or among the others."""

    def measure(ids: Sequence[str]) -> float | None:
        chosen = [order_id for order_id in ids if labels[order_id].needs_review == needs_review]
        return _share(sum(decided[order_id] for order_id in chosen), len(chosen))

    return measure


def percentile(values: Iterable[float], share: float) -> float:
    """The nearest-rank percentile, so it is always a value that happened."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def median(values: Iterable[float]) -> float:
    return statistics.median(values)
