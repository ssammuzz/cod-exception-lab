"""Asks a model about every order of a set, and saves each answer.

    python evaluation/run.py --url http://127.0.0.1:8080/v1 --model qwen3.5-4b \
        --data development --out results/pilot.jsonl

It asks one order at a time, without its label. If it stops, run it again with the same file:
it goes on with the ones that are missing. A key goes in the variable MODEL_KEY.
"""

import argparse
import hashlib
import json
import os
import random
import time
from pathlib import Path

from cod_exception_lab import __version__
from cod_exception_lab.assistant import PROMPT, ChatServer, consult
from dataset import DATA, load_orders


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--data", required=True, choices=sorted(p.name for p in DATA.iterdir()))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--repeats", type=int, nargs="+", default=[1])
    parser.add_argument("--part", default="1/1", help="which part of the orders, such as 2/4")
    parser.add_argument("--prompt", type=Path, help="a file to use instead of the final prompt")
    parser.add_argument("--options", type=json.loads, default={})
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--server", default="", help="what runs the model, for the record")
    args = parser.parse_args()

    prompt = args.prompt.read_text("utf-8") if args.prompt else PROMPT
    model = ChatServer(
        args.url, args.model, os.environ.get("MODEL_KEY", ""), args.timeout, options=args.options
    )
    settings = {
        "model": args.model,
        "server": args.server,
        "data": args.data,
        "options": args.options,
        "timeout": args.timeout,
        "prompt": hashlib.sha256(prompt.encode()).hexdigest()[:12],
        "orders": hashlib.sha256((DATA / args.data / "orders.jsonl").read_bytes()).hexdigest()[:12],
        "version": __version__,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    lines = args.out.read_text("utf-8").splitlines() if args.out.exists() else []
    if not lines:
        lines = [json.dumps(settings)]
        args.out.write_text(lines[0] + "\n", "utf-8")
    if json.loads(lines[0]) != settings:
        parser.error(f"{args.out} has results with other settings")
    done = {(row["id"], row["repeat"]) for row in map(json.loads, lines[1:])}

    number, parts = map(int, args.part.split("/"))
    orders = load_orders(args.data)
    for repeat in args.repeats:
        ids = sorted(orders)[number - 1 :: parts]
        # Another order in every repeat, so that no order always gets the same moment.
        random.Random(repeat).shuffle(ids)
        for order_id in ids:
            if (order_id, repeat) in done:
                continue
            start = time.perf_counter()
            result = consult(model, orders[order_id], prompt)
            opinion = result.opinion
            row = {
                "id": order_id,
                "repeat": repeat,
                "needs_review": opinion.needs_review if opinion else None,
                "reasons": sorted(opinion.reasons) if opinion else None,
                "seconds": round(time.perf_counter() - start, 3),
                "input_tokens": sum(reply.input_tokens for reply in result.replies),
                "output_tokens": sum(reply.output_tokens for reply in result.replies),
                "errors": result.errors,
                "answers": [reply.text for reply in result.replies],
            }
            with args.out.open("a", encoding="utf-8") as file:
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(order_id, repeat, row["needs_review"], f"{row['seconds']} s", flush=True)


if __name__ == "__main__":
    main()
