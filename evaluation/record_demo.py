"""Runs the real API with a few synthetic orders, and saves what happened for the dashboard.

    DEMO_DATABASE_URL=postgresql://... python evaluation/record_demo.py

It deletes what the database has. The answers of the model are the ones that Swift-Qwen4-35B gave
in the evaluation, so it does not need a model. One failure is simulated, to show what happens.
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from fastapi.testclient import TestClient

from cod_exception_lab import __version__
from cod_exception_lab.access import hash_key
from cod_exception_lab.api import app
from cod_exception_lab.assistant import ModelError, Reply, describe
from dataset import DATA, load_orders

FOLDER = Path(__file__).parent
OUT = FOLDER / "results" / "demo" / "recording.json"
ROLES = ("store", "reviewer", "auditor")


class SavedAnswers:
    """Repeats what the model answered in the evaluation."""

    name = "qwen4-35b"

    def __init__(self) -> None:
        file = FOLDER / "results" / self.name / "answers.jsonl"
        rows = [json.loads(line) for line in file.read_text("utf-8").splitlines()[1:]]
        self.rows = {row["id"]: row for row in rows if row["repeat"] == 1}
        self.ids = {describe(order): order_id for order_id, order in ORDERS.items()}
        self.works = True

    def ask(self, system: str, user: str, *, retry: bool = False) -> Reply:
        if not self.works:
            raise ModelError("the model took too long")
        row = self.rows[self.ids[user]]
        return Reply(row["answers"][-1], row["input_tokens"], row["output_tokens"], row["seconds"])


ORDERS = load_orders("evaluation")


class Recorder:
    def __init__(self, clients: dict[str, TestClient]) -> None:
        self.clients = clients
        self.steps: list[dict[str, Any]] = []

    def __call__(self, note: str, role: str, method: str, path: str, body: Any = None) -> Any:
        response = self.clients[role].request(method, path, json=body)
        answer = response.json() if response.content else None
        self.steps.append(
            {
                "note": note,
                "role": role,
                "request": f"{method} {path}",
                "status": response.status_code,
                "answer": _short(answer),
            }
        )
        return answer


def _short(answer: Any) -> Any:
    """The part of the answer that says what happened."""
    names = ("review", "needs_review", "reasons", "summary", "model_use", "detail", "database")
    if isinstance(answer, dict):
        return {name: answer[name] for name in (*names, "model") if name in answer}
    return None


def main() -> None:
    url = os.environ["DEMO_DATABASE_URL"]
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    os.environ["DATABASE_URL"] = url
    os.environ["TIME_ZONE"] = "America/Bogota"
    os.environ["API_KEYS"] = ",".join(f"demo-{r}:{r}:{hash_key(f'{r}-key')}" for r in ROLES)
    rows = {
        row["id"]: row
        for row in map(
            json.loads,
            (DATA / "evaluation" / "orders.jsonl").read_text("utf-8").splitlines(),
        )
    }

    with TestClient(app):
        clients = {
            role: TestClient(app, headers={"Authorization": f"Bearer {role}-key"}) for role in ROLES
        }
        model = SavedAnswers()
        app.state.model = model
        record = Recorder(clients)

        def decide(order_id: str, decision: str) -> None:
            path = f"/orders/{order_id}/decisions"
            record("A person decides", "reviewer", "POST", path, {"decision": decision})

        def send(order_id: str) -> dict:
            row = rows[order_id]
            details = row["details"] | {"updated_at": row["events"][0]["occurred_at"]}
            events = [
                event | {"source": "synthetic", "event_id": f"{order_id}-{n}", "order_id": order_id}
                for n, event in enumerate(row["events"], 1)
            ]
            for event in events:
                record("The store sends the order", "store", "POST", "/events", event)
            record("And its details", "store", "PUT", f"/orders/{order_id}/details", details)
            for number, message in enumerate(row["messages"], 1):
                body = message | {
                    "source": "synthetic-chat",
                    "message_id": f"{order_id}-{number}",
                    "order_id": order_id,
                }
                record(f"A message of the {message['author']}", "store", "POST", "/messages", body)
            return events[-1]

        event = send("e007")
        record("The same event arrives again", "store", "POST", "/events", event)
        changed = event | {"charged_amount": 1}
        record("Same key, another amount", "store", "POST", "/events", changed)
        record("Rules are enough", "reviewer", "POST", "/orders/e007/reviews")
        record(
            "A person decides", "reviewer", "POST", "/orders/e007/decisions", {"decision": "hold"}
        )

        send("e142")
        record("A simple confirmation", "reviewer", "POST", "/orders/e142/reviews")
        record(
            "A person decides", "reviewer", "POST", "/orders/e142/decisions", {"decision": "ship"}
        )

        send("e138")
        record("The model reads the messages", "reviewer", "POST", "/orders/e138/reviews")
        record("Nothing changed since then", "reviewer", "POST", "/orders/e138/reviews")
        record(
            "A person decides", "reviewer", "POST", "/orders/e138/decisions", {"decision": "hold"}
        )

        send("e020")
        model.works = False
        record("Simulated: the model does not answer", "reviewer", "POST", "/orders/e020/reviews")
        model.works = True
        record("It works again", "reviewer", "POST", "/orders/e020/reviews")
        record("The store tries to read an order", "store", "GET", "/orders/e020")
        record("Is the service working?", "store", "GET", "/health")
        audit = clients["auditor"].get("/audit").json()

    recording = {
        "recorded_at": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}",
        "version": __version__,
        "steps": record.steps,
        "audit": sorted(audit, key=lambda entry: entry["entry_id"]),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", "utf-8")


if __name__ == "__main__":
    main()
