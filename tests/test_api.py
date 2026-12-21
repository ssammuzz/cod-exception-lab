"""The HTTP API against PostgreSQL. The IDs match the table in docs/rules.md."""

import json

import pytest
from fastapi.testclient import TestClient

from cod_exception_lab.api import app

EVENT = {
    "source": "demo-store",
    "event_id": "evt-001",
    "order_id": "order-001",
    "status": "confirmed",
    "occurred_at": "2026-12-21T12:00:00Z",
    "agreed_amount": 50_000,
    "agreed_currency": "COP",
    "charged_amount": 55_000,
    "charged_currency": "COP",
    "stock": 1,
}


@pytest.fixture
def client(conn, database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", database_url)
    with TestClient(app) as client:
        yield client


def test_event_is_saved_and_reviewed(client):
    response = client.post("/events", json=EVENT)
    assert response.status_code == 201
    assert response.json() == {"order_id": "order-001", "review": ["amount_mismatch"]}

    order = client.get("/orders/order-001").json()
    assert order == {
        "order_id": "order-001",
        "status": "confirmed",
        "updated_at": "2026-12-21T12:00:00Z",
        "events": [
            {
                "source": "demo-store",
                "event_id": "evt-001",
                "status": "confirmed",
                "occurred_at": "2026-12-21T12:00:00Z",
                "review": ["amount_mismatch"],
            }
        ],
    }


def test_f02_repeated_event_gets_the_same_answer(client):
    first = client.post("/events", json=EVENT)
    again = client.post("/events", json=EVENT)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert len(client.get("/orders/order-001").json()["events"]) == 1


def test_f03_conflict_returns_409(client):
    client.post("/events", json=EVENT)
    response = client.post("/events", json=EVENT | {"charged_amount": 50_000})
    assert response.status_code == 409


@pytest.mark.parametrize("field", EVENT)
def test_f04_missing_field_returns_422(client, field):
    event = {name: value for name, value in EVENT.items() if name != field}
    response = client.post("/events", json=event)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source", " "),
        ("event_id", "a\x00b"),
        ("order_id", "x" * 101),
        ("status", "lost"),
        ("occurred_at", "2026-12-21T12:00:00"),
        ("occurred_at", "9999-12-31T23:59:59-10:00"),
        ("agreed_amount", -1),
        ("agreed_amount", 50_000.5),
        ("agreed_amount", "50000"),
        ("charged_amount", True),
        ("charged_amount", 2**63),
        ("charged_currency", "cop"),
        ("stock", 2**31),
        ("discount", 10),
    ],
)
def test_invalid_value_returns_422_and_saves_nothing(client, field, value):
    assert client.post("/events", json=EVENT | {field: value}).status_code == 422
    assert client.get("/orders/order-001").status_code == 404


@pytest.mark.parametrize(
    ("field", "text"),
    [("agreed_amount", "NaN"), ("agreed_amount", "1e999"), ("event_id", r'"\ud800"')],
    ids=["not_a_number", "infinite", "broken_text"],
)
def test_values_that_json_cannot_repeat_return_422(client, field, text):
    body = json.dumps(EVENT).replace(json.dumps(EVENT[field]), text, 1)
    response = client.post("/events", content=body)
    assert response.status_code == 422
    assert "input" not in response.json()["detail"][0]


def test_largest_values_are_saved(client):
    largest = {"agreed_amount": 2**63 - 1, "charged_amount": 2**63 - 1, "stock": 2**31 - 1}
    assert client.post("/events", json=EVENT | largest).status_code == 201


def test_unknown_order_returns_404(client):
    assert client.get("/orders/missing").status_code == 404


def test_does_not_start_without_a_database(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"), TestClient(app):
        pass
