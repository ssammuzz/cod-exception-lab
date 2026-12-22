"""Measures how long the rules take. The result depends on the computer.

python evaluation/rules_speed.py "2 cores of an Intel Xeon"
"""

import json
import sys
import time
from pathlib import Path

from cod_exception_lab.orders import required_reviews
from cod_exception_lab.text_rules import text_reviews
from dataset import load_orders
from metrics import median, percentile

OUT = Path(__file__).parent / "results" / "rules" / "speed.json"
PASSES = 50


def main() -> None:
    orders = load_orders("evaluation").values()
    times: dict[str, list[float]] = {"Rules": [], "Improved rules": []}
    for _ in range(PASSES):
        for order in orders:
            start = time.perf_counter()
            required_reviews(order)
            middle = time.perf_counter()
            text_reviews(order)
            times["Rules"].append(middle - start)
            times["Improved rules"].append(time.perf_counter() - start)
    result = {
        "computer": sys.argv[1],
        "python": sys.version.split()[0],
        "measurements": PASSES * len(orders),
        "seconds": {
            name: {"median": median(values), "p95": percentile(values, 0.95)}
            for name, values in times.items()
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
