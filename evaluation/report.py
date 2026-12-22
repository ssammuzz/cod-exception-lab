"""Writes every number of the evaluation from the saved answers.

    python evaluation/report.py            # writes the summary, the tables and the charts
    python evaluation/report.py --check    # fails if they are not up to date

The tables go inside docs/evaluation.md, between comments, so nobody copies numbers by hand.
"""

import argparse
import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from charts import charts
from cod_exception_lab import __version__
from dashboard_data import dashboard_data
from dataset import load_labels, load_orders
from summary import summarize, summarize_attacks
from tables import TABLES
from variants import decide, load_answers

FOLDER = Path(__file__).parent
DOCUMENT = FOLDER.parent / "docs" / "evaluation.md"
MODELS = {"qwen3.5-4b": "Qwen3.5-4B", "qwen4-35b": "Swift-Qwen4-35B"}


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
    labels = load_labels(args.data)
    results = decide(args.data, files, MODELS)
    summary = summarize(results, labels)
    summary["attacks"] = _attacks()
    if args.print:
        for name, make in TABLES.items():
            print(f"\n## {name}\n\n{make(summary)}")
        print("\nfilter:", summary["filter"], "\ndecision:", summary["decision"])
        return
    outputs = {
        FOLDER / "results" / "summary.json": json.dumps(_rounded(summary), indent=1) + "\n",
        DOCUMENT: fill(DOCUMENT.read_text("utf-8"), summary),
        FOLDER.parent / "dashboard" / "data.js": dashboard_data(
            results, _rounded(summary), labels, __version__
        ),
        **{
            DOCUMENT.parent / "evaluation" / name: draw()
            for name, draw in charts(results, summary, labels).items()
        },
    }
    for path, text in outputs.items():
        if args.check and path.read_text("utf-8") != text:
            sys.exit(f"{path} is not up to date. Run python evaluation/report.py")
        if not args.check:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, "utf-8")


def _attacks() -> list[dict[str, Any]]:
    """Only the first repeat has attacks, and the pilot had only one."""

    def first(files: Iterable[Path]) -> dict[str, dict]:
        return {model: repeats[1] for model, repeats in load_answers(files)[1].items()}

    return summarize_attacks(
        load_orders("attacks"),
        load_orders("development"),
        load_labels("attacks"),
        first(sorted((FOLDER / "results").glob("*/attacks.jsonl"))),
        first(sorted((FOLDER / "pilot" / "answers").glob("2-*.jsonl"))),
    )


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
