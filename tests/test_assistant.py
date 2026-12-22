"""The model is simulated here. These tests say how its answers are used, not how good it is."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from time import sleep

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cod_exception_lab.assistant import (
    ChatServer,
    ModelError,
    consult,
    describe,
    hide_contacts,
    read_opinion,
)
from factories import SimulatedModel, make_order, opinion


def test_a_valid_answer():
    result = read_opinion(json.dumps(opinion("date_change", summary="Wants another day.")))
    assert (result.needs_review, result.reasons) == (True, {"date_change"})
    assert result.summary == "Wants another day."


@pytest.mark.parametrize(
    "answer",
    [
        "Sure! It needs a review.",
        "[]",
        json.dumps({"needs_review": True}),
        json.dumps(opinion("date_change") | {"extra": 1}),
        json.dumps(opinion("ship_it_now")),
        json.dumps(opinion("date_change") | {"needs_review": "yes"}),
        json.dumps(opinion("date_change") | {"needs_review": False}),
        json.dumps(opinion() | {"reasons": [["date_change"]]}),
        json.dumps(opinion() | {"summary": None}),
    ],
)
def test_f12_an_answer_with_another_shape_is_not_used(answer):
    with pytest.raises(ModelError):
        read_opinion(answer)


@given(
    st.recursive(
        st.none() | st.booleans() | st.text(), lambda x: st.lists(x) | st.dictionaries(st.text(), x)
    )
)
def test_any_answer_is_read_or_refused(answer):
    with pytest.raises(ModelError):
        read_opinion(json.dumps(answer))


def test_it_asks_once_more_and_then_gives_up():
    model = SimulatedModel("nonsense", opinion("unclear"))
    result = consult(model, make_order("mmm"))
    assert result.opinion and result.opinion.reasons == {"unclear"}
    assert (len(result.replies), result.errors) == (2, ["the answer is not JSON"])

    model = SimulatedModel(ModelError("the model took too long"), "nonsense")
    result = consult(model, make_order("mmm"))
    assert result.opinion is None
    assert len(result.errors) == 2


def test_the_model_only_sees_this_order_without_identifiers():
    order = make_order("Mi número es 300 123 4567 y mi correo ana@example.com")
    text = describe(order)
    assert "order-001" not in text and "evt-001" not in text
    assert "300 123 4567" not in text and "ana@example.com" not in text
    assert "Calle 10 # 5-51" in text  # It is needed to compare addresses.


@pytest.mark.parametrize("text", ["$1.234.567", "Carrera 45 # 108-22, apto 301", "del 12 al 15"])
def test_prices_addresses_and_dates_are_not_contacts(text):
    assert hide_contacts(text) == text


def test_a_long_conversation_is_cut():
    text = describe(make_order(*[f"{number} " + "a" * 5_000 for number in range(50)]))
    messages = json.loads(text)["messages"]
    assert len(messages) == 20
    assert messages[-1]["text"].startswith("49 ")
    assert max(len(message["text"]) for message in messages) == 1_000


@pytest.fixture
def server():
    """A server on this computer that answers what the test says."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.server.requests.append(  # type: ignore[attr-defined]
                (
                    self.path,
                    dict(self.headers),
                    json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
                )
            )
            status, headers, body = self.server.answer(self.path)  # type: ignore[attr-defined]
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self.server.requests.append((self.path, dict(self.headers), None))  # type: ignore[attr-defined]
            self.send_response(404)
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


def chat_answer(text: str) -> bytes:
    usage = {"prompt_tokens": 7, "completion_tokens": 3}
    return json.dumps({"choices": [{"message": {"content": text}}], "usage": usage}).encode()


def client(server, **settings) -> ChatServer:
    return ChatServer(
        f"http://127.0.0.1:{server.server_port}/v1", "a-model", "secret-key", **settings
    )


def test_what_is_sent_to_the_server(server):
    server.answer = lambda path: (200, {}, chat_answer("hello"))
    reply = client(server).ask("system", "user")
    assert (reply.text, reply.input_tokens, reply.output_tokens) == ("hello", 7, 3)
    [(path, headers, body)] = server.requests
    assert path == "/v1/chat/completions"
    assert headers["Authorization"] == "Bearer secret-key"
    assert body["temperature"] == 0
    assert "tools" not in body


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        ((500, {}, b""), "answered 500"),
        ((200, {}, b"<html>"), "could not be used"),
        ((200, {}, b'{"choices": []}'), "could not be used"),
        ((200, {}, chat_answer(None)), "no text"),  # type: ignore[arg-type]
    ],
)
def test_f12_a_broken_server_is_a_model_error(server, answer, message):
    server.answer = lambda path: answer
    with pytest.raises(ModelError, match=message):
        client(server).ask("system", "user")


def test_f12_a_slow_server_is_a_model_error(server):
    def slow(path):
        sleep(0.5)
        return 200, {}, chat_answer("late")

    server.answer = slow
    with pytest.raises(ModelError, match="too long"):
        client(server, timeout=0.1).ask("system", "user")


def test_a_server_that_is_off_is_a_model_error():
    with pytest.raises(ModelError, match="could not be used"):
        ChatServer("http://127.0.0.1:1/v1", "a-model").ask("system", "user")


def test_the_key_does_not_follow_a_redirect(server):
    server.answer = lambda path: (302, {"Location": "/elsewhere"}, b"")
    with pytest.raises(ModelError):
        client(server).ask("system", "user")
    (_, first, _), (path, second, _) = server.requests
    assert path == "/elsewhere"
    assert "Authorization" in first and "Authorization" not in second


def test_the_key_is_not_in_the_text_of_the_object(server):
    assert "secret-key" not in repr(client(server))
