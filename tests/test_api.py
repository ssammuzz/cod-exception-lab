"""The HTTP API against PostgreSQL. The IDs match the table in docs/rules.md."""

import json
import logging

import psycopg
import pytest
from fastapi.testclient import TestClient

from cod_exception_lab.access import hash_key
from cod_exception_lab.api import app
from cod_exception_lab.assistant import ModelError
from factories import SimulatedModel, opinion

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


DETAILS = {
    "product": "Bolso cruzado",
    "variant": "negro",
    "quantity": 1,
    "address": "Calle 10 # 5-51, Cali",
    "delivery_date": "2026-12-24",
    "updated_at": "2026-12-21T12:00:00Z",
}
MESSAGE = {
    "source": "demo-chat",
    "message_id": "msg-001",
    "order_id": "order-001",
    "author": "customer",
    "sent_at": "2026-12-21T12:05:00Z",
    "text": "Una cosita, es que me quedó una duda con lo del regalo",
}
GOOD_EVENT = EVENT | {"charged_amount": 50_000}


class Users:
    """One client for each role, on the same running API."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        for role in ("store", "reviewer", "auditor"):
            headers = {"Authorization": f"Bearer {role}-key"}
            setattr(self, role, TestClient(app, headers=headers, raise_server_exceptions=False))


@pytest.fixture
def users(conn, database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", database_url)
    keys = [
        f"a-{role}:{role}:{hash_key(f'{role}-key')}" for role in ("store", "reviewer", "auditor")
    ]
    monkeypatch.setenv("API_KEYS", ", ".join(keys))
    monkeypatch.delenv("MODEL_URL", raising=False)
    with TestClient(app) as client:
        yield Users(client)


@pytest.fixture
def client(users):
    """Sends with the key of the store and reads with the one of the reviewer."""

    class Both:
        post = staticmethod(users.store.post)
        get = staticmethod(users.reviewer.get)

    return Both


@pytest.fixture
def model(users):
    """Put a simulated model with these answers."""

    def put(*answers):
        app.state.model = SimulatedModel(*answers)
        return app.state.model

    return put


def test_event_is_saved_and_reviewed(client):
    response = client.post("/events", json=EVENT)
    assert response.status_code == 201
    assert response.json() == {"order_id": "order-001", "review": ["amount_mismatch"]}

    order = client.get("/orders/order-001").json()
    assert order == {
        "details": None,
        "messages": [],
        "last_review": None,
        "review_is_current": False,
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


def test_does_not_start_without_keys(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://nowhere")
    monkeypatch.delenv("API_KEYS", raising=False)
    with pytest.raises(RuntimeError, match="API_KEYS"), TestClient(app):
        pass


# --- Details, messages and reviews


def test_everything_about_an_order_is_read_together(users):
    users.store.post("/events", json=GOOD_EVENT)
    assert users.store.put("/orders/order-001/details", json=DETAILS).status_code == 204
    assert users.store.post("/messages", json=MESSAGE).status_code == 204
    order = users.reviewer.get("/orders/order-001").json()
    assert order["details"] == {name: DETAILS[name] for name in DETAILS if name != "updated_at"}
    assert [message["text"] for message in order["messages"]] == [MESSAGE["text"]]


def test_messages_and_details_can_arrive_before_the_order(users):
    users.store.post("/messages", json=MESSAGE)
    users.store.put("/orders/order-001/details", json=DETAILS)
    assert users.reviewer.get("/orders/order-001").status_code == 404
    users.store.post("/events", json=GOOD_EVENT)
    order = users.reviewer.get("/orders/order-001").json()
    assert order["details"] and order["messages"]


def test_a_repeated_message_is_kept_once_and_a_different_one_is_a_conflict(users):
    users.store.post("/events", json=GOOD_EVENT)
    assert users.store.post("/messages", json=MESSAGE).status_code == 204
    assert users.store.post("/messages", json=MESSAGE).status_code == 204
    assert users.store.post("/messages", json=MESSAGE | {"text": "otro"}).status_code == 409
    assert len(users.reviewer.get("/orders/order-001").json()["messages"]) == 1


def test_the_newest_details_win(users):
    users.store.post("/events", json=GOOD_EVENT)
    newer = DETAILS | {"quantity": 2, "updated_at": "2026-12-21T13:00:00Z"}
    assert users.store.put("/orders/order-001/details", json=newer).status_code == 204
    assert users.store.put("/orders/order-001/details", json=DETAILS).status_code == 204
    assert users.reviewer.get("/orders/order-001").json()["details"]["quantity"] == 2
    same_time = newer | {"quantity": 3}
    assert users.store.put("/orders/order-001/details", json=same_time).status_code == 409


@pytest.mark.parametrize(
    "change", [{"text": " "}, {"text": "a\x00b"}, {"text": "a" * 2_001}, {"author": "courier"}]
)
def test_invalid_message_returns_422(users, change):
    assert users.store.post("/messages", json=MESSAGE | change).status_code == 422


def test_a_review_uses_the_rules_and_the_model(users, model):
    model(opinion("unclear", summary="The customer has a question about a gift."))
    users.store.post("/events", json=GOOD_EVENT)
    users.store.post("/messages", json=MESSAGE)
    response = users.reviewer.post("/orders/order-001/reviews")
    assert response.status_code == 201
    review = response.json()
    assert (review["needs_review"], review["reasons"]) == (True, ["unclear"])
    assert (review["model_use"], review["model"]) == ("answered", "simulated")
    assert (review["input_tokens"], review["output_tokens"]) == (100, 20)


def test_an_order_that_did_not_change_is_not_paid_twice(users, model):
    asked = model(opinion(), opinion("unclear"))
    users.store.post("/events", json=GOOD_EVENT)
    users.store.post("/messages", json=MESSAGE)
    first = users.reviewer.post("/orders/order-001/reviews")
    again = users.reviewer.post("/orders/order-001/reviews")
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert len(asked.questions) == 1

    users.store.post("/messages", json=MESSAGE | {"message_id": "msg-002", "text": "¿Hola?"})
    assert not users.reviewer.get("/orders/order-001").json()["review_is_current"]
    assert users.reviewer.post("/orders/order-001/reviews").json()["needs_review"]


def test_f12_a_model_that_fails_loses_nothing(users, model):
    model("nonsense", ModelError("the model took too long"), opinion("unclear"))
    users.store.post("/events", json=EVENT | {"charged_amount": 50_000})
    users.store.post("/messages", json=MESSAGE)
    review = users.reviewer.post("/orders/order-001/reviews").json()
    assert (review["needs_review"], review["model_use"]) == (False, "failed")
    assert len(users.reviewer.get("/orders/order-001").json()["messages"]) == 1
    # It can be asked again.
    review = users.reviewer.post("/orders/order-001/reviews").json()
    assert (review["needs_review"], review["model_use"]) == (True, "answered")


def test_the_model_is_asked_without_holding_a_connection(users, model):
    users.store.post("/events", json=GOOD_EVENT)
    users.store.post("/messages", json=MESSAGE)
    asked = model(opinion())
    normal_ask = asked.ask

    def ask(*args, **kwargs):
        stats = app.state.pool.get_stats()
        assert stats["pool_available"] == stats["pool_size"]
        return normal_ask(*args, **kwargs)

    asked.ask = ask
    assert users.reviewer.post("/orders/order-001/reviews").status_code == 201


def test_the_tokens_of_a_day_have_a_limit(users, model):
    app.state.daily_tokens = 100
    asked = model(opinion())
    for number in (1, 2):
        order = {"order_id": f"order-{number}"}
        users.store.post("/events", json=GOOD_EVENT | order | {"event_id": f"evt-{number}"})
        users.store.post("/messages", json=MESSAGE | order | {"message_id": f"msg-{number}"})
    uses = [users.reviewer.post(f"/orders/order-{n}/reviews").json()["model_use"] for n in (1, 2)]
    assert uses == ["answered", "over_limit"]
    assert len(asked.questions) == 1


def test_a_person_decides_about_the_current_review(users):
    users.store.post("/events", json=EVENT)
    decide = {"decision": "hold", "note": "Call the customer about the price"}
    assert users.reviewer.post("/orders/order-001/decisions", json=decide).status_code == 409
    users.reviewer.post("/orders/order-001/reviews")
    assert users.reviewer.post("/orders/order-001/decisions", json=decide).status_code == 201
    users.store.post("/messages", json=MESSAGE)
    assert users.reviewer.post("/orders/order-001/decisions", json=decide).status_code == 409


# --- Who can do what

REQUESTS = [
    ("store", "POST", "/events", EVENT),
    ("store", "PUT", "/orders/order-001/details", DETAILS),
    ("store", "POST", "/messages", MESSAGE),
    ("reviewer", "GET", "/orders/order-001", None),
    ("reviewer", "POST", "/orders/order-001/reviews", None),
    ("reviewer", "POST", "/orders/order-001/decisions", {"decision": "ship"}),
    ("auditor", "GET", "/audit", None),
]


@pytest.mark.parametrize(("role", "method", "path", "body"), REQUESTS)
def test_only_one_role_can_use_each_path(users, role, method, path, body):
    for other in ("store", "reviewer", "auditor"):
        status = getattr(users, other).request(method, path, json=body).status_code
        assert (status == 403) == (other != role)
    assert users.client.request(method, path, json=body).status_code == 401
    wrong = {"Authorization": "Bearer wrong"}
    assert users.client.request(method, path, json=body, headers=wrong).status_code == 401


def test_every_path_is_in_the_list_of_permissions():
    listed = {(method, path.replace("order-001", "{order_id}")) for _, method, path, _ in REQUESTS}
    declared = {
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    }
    assert declared - listed == {("GET", "/health")}


def test_the_audit_says_who_did_what_without_private_text(users):
    users.store.post("/events", json=EVENT)
    users.store.post("/events", json=EVENT)  # A repeat is not a new action.
    users.store.put("/orders/order-001/details", json=DETAILS)
    users.store.post("/messages", json=MESSAGE)
    users.reviewer.post("/orders/order-001/reviews")
    users.reviewer.post("/orders/order-001/decisions", json={"decision": "hold"})
    users.store.get("/orders/order-001")
    entries = [
        (entry["actor"], entry["action"], entry["result"])
        for entry in reversed(users.auditor.get("/audit").json())
    ]
    assert entries == [
        ("a-store", "save event", "confirmed"),
        ("a-store", "save details", "ok"),
        ("a-store", "save message", "customer"),
        ("a-reviewer", "review order", "review, off"),
        ("a-reviewer", "decide", "hold"),
        ("a-store", "GET /orders/{order_id}", "denied"),
    ]
    text = users.auditor.get("/audit").text
    assert "regalo" not in text and "Calle" not in text and "key" not in text


@pytest.mark.parametrize("table", ["events", "messages", "decisions", "audit_log"])
def test_what_happened_cannot_be_rewritten(users, conn, table):
    users.store.post("/events", json=EVENT)
    users.store.post("/messages", json=MESSAGE)
    users.reviewer.post("/orders/order-001/reviews")
    users.reviewer.post("/orders/order-001/decisions", json={"decision": "hold"})
    for change in (f"DELETE FROM {table}", f"UPDATE {table} SET order_id = 'x'"):
        if table == "decisions":
            change = change.replace("order_id", "note")
        with pytest.raises(psycopg.errors.RaiseException, match="only accepts new rows"):
            conn.execute(change)


def test_logs_have_no_content(users, caplog):
    with caplog.at_level(logging.INFO, logger="cod_exception_lab"):
        users.store.post("/messages", json=MESSAGE)
    [line] = [
        json.loads(record.message)
        for record in caplog.records
        if record.name == "cod_exception_lab"
    ]
    assert line["path"] == "/messages" and line["status"] == 204
    assert "regalo" not in caplog.text and "store-key" not in caplog.text


# --- When something is broken


def test_health(users):
    assert users.client.get("/health").json() == {"database": "ok", "model": "off"}


def test_a_database_that_does_not_answer_returns_503(users, monkeypatch):
    def no_connection(*args, **kwargs):
        raise psycopg.OperationalError("password=hunter2 host=db")

    monkeypatch.setattr(app.state.pool, "connection", no_connection)
    response = users.store.post("/events", json=EVENT)
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "30"
    assert "hunter2" not in response.text


def test_the_day_of_a_message_is_the_one_of_the_store(users, monkeypatch):
    monkeypatch.setenv("TIME_ZONE", "America/Bogota")
    with TestClient(app):  # It reads the settings when it starts.
        app.state.model = model = SimulatedModel(opinion())
        users.store.post("/events", json=GOOD_EVENT)
        users.store.put("/orders/order-001/details", json=DETAILS)
        # It is already the 22nd in UTC.
        users.store.post("/messages", json=MESSAGE | {"sent_at": "2026-12-21T21:30:00-05:00"})
        users.reviewer.post("/orders/order-001/reviews")
    assert '"at": "2026-12-21 21:30"' in model.questions[0]


def test_an_event_and_its_audit_are_saved_together(users, conn, monkeypatch):
    def broken(*args):
        raise psycopg.OperationalError("the connection was lost")

    monkeypatch.setattr("cod_exception_lab.records.audit", broken)
    assert users.store.post("/events", json=EVENT).status_code == 503
    assert conn.execute("SELECT count(*) FROM events").fetchone() == (0,)
