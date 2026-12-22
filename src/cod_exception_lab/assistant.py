"""Asks a language model for an opinion about one order.

The model only reads text and answers with text. It has no tools, no database and no other
orders, and its answer is only used if it has the expected shape.
"""

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from importlib.resources import files
from typing import Protocol

from cod_exception_lab.classifier import ExceptionCode
from cod_exception_lab.orders import OrderSnapshot
from cod_exception_lab.text_rules import TextReason

PROMPT = files("cod_exception_lab").joinpath("prompt.txt").read_text("utf-8")
REASONS = frozenset({*ExceptionCode, *TextReason})
# A long conversation cannot use up the budget. The newest messages matter most.
MAX_MESSAGES = 20
MAX_CHARACTERS = 1_000

ANSWER_SHAPE: dict[str, object] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "maxLength": 300},
        "reasons": {"type": "array", "items": {"enum": sorted(REASONS)}, "maxItems": 5},
        "needs_review": {"type": "boolean"},
    },
    "required": ["summary", "reasons", "needs_review"],
    "additionalProperties": False,
}
FIELDS = {"summary", "reasons", "needs_review"}


class ModelError(Exception):
    """The model did not give an answer that can be used."""


@dataclass(frozen=True, slots=True)
class Opinion:
    needs_review: bool
    reasons: frozenset[str]
    summary: str


@dataclass(frozen=True, slots=True)
class Reply:
    """What a server answered, and what it cost."""

    text: str
    input_tokens: int
    output_tokens: int
    seconds: float


class Model(Protocol):
    @property
    def name(self) -> str: ...

    def ask(self, system: str, user: str, *, retry: bool = False) -> Reply: ...


def describe(order: OrderSnapshot) -> str:
    """The order as the model sees it. It has no identifiers and no contact data."""
    details = order.details
    description: dict[str, object] = {}
    if details:
        description["registered"] = {
            "product": details.product,
            "variant": details.variant,
            "quantity": details.quantity,
            "address": details.address,
            "delivery_date": f"{details.delivery_date:%A} {details.delivery_date}",
        }
    description["history"] = [
        {
            "status": event.status,
            "at": f"{event.occurred_at:%Y-%m-%d %H:%M}",
            "agreed_price": money(event.agreed_amount, event.agreed_currency),
            "charge": money(event.charged_amount, event.charged_currency),
            "stock": event.stock,
        }
        for event in order.events
    ]
    description["messages"] = [
        {
            "from": message.author,
            "at": f"{message.sent_at:%Y-%m-%d %H:%M}",
            "text": hide_contacts(message.text)[:MAX_CHARACTERS],
        }
        for message in order.messages[-MAX_MESSAGES:]
    ]
    return json.dumps(description, ensure_ascii=False, indent=1)


def money(amount: int, currency: str) -> str:
    """Colombian pesos do not use cents. The other currencies are saved in cents."""
    return f"{amount} {currency}" if currency == "COP" else f"{amount / 100:.2f} {currency}"


def hide_contacts(text: str) -> str:
    """Remove emails, phones and long numbers, such as identity documents."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", text)
    return re.sub(r"(?<![\w#$])\+?\d(?:[ .-]?\d){6,}(?!\w)", "[number]", text)


def read_opinion(text: str) -> Opinion:
    """Check every part of the answer. Raise ``ModelError`` if something is not as expected."""
    try:
        answer = json.loads(text)
    except ValueError:
        raise ModelError("the answer is not JSON") from None
    if not isinstance(answer, dict) or answer.keys() != FIELDS:
        raise ModelError("the answer does not have the expected fields")
    summary, reasons, needs_review = answer["summary"], answer["reasons"], answer["needs_review"]
    if not isinstance(summary, str) or not isinstance(needs_review, bool):
        raise ModelError("a field has the wrong type")
    if not isinstance(reasons, list) or not all(
        isinstance(reason, str) and reason in REASONS for reason in reasons
    ):
        raise ModelError("there is an unknown reason")
    if needs_review != bool(reasons):
        raise ModelError("the decision does not match the reasons")
    return Opinion(needs_review, frozenset(reasons), summary[:300])


@dataclass(slots=True)
class Consultation:
    """One question to the model, with its retry. It never raises."""

    opinion: Opinion | None = None
    replies: list[Reply] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def consult(model: Model, order: OrderSnapshot, prompt: str = PROMPT) -> Consultation:
    """Ask once, and once more if the answer cannot be used."""
    result = Consultation()
    for attempt in range(2):
        try:
            reply = model.ask(prompt, describe(order), retry=attempt > 0)
            result.replies.append(reply)
            result.opinion = read_opinion(reply.text)
            break
        except ModelError as error:
            result.errors.append(str(error))
    return result


@dataclass(frozen=True, slots=True)
class ChatServer:
    """A server with the chat API of OpenAI, such as llama.cpp, vLLM, Ollama or a provider."""

    url: str
    name: str
    key: str = field(default="", repr=False)
    timeout: float = 60
    max_tokens: int = 300
    options: Mapping[str, object] = field(default_factory=dict)
    clock: Callable[[], float] = time.monotonic

    def ask(self, system: str, user: str, *, retry: bool = False) -> Reply:
        body = {
            "model": self.name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "max_tokens": self.max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "review", "strict": True, "schema": ANSWER_SHAPE},
            },
            **self.options,
        }
        if retry:
            # The same question at temperature 0 would get the same answer.
            body["temperature"] = 0.7
        request = urllib.request.Request(
            f"{self.url.rstrip('/')}/chat/completions",
            json.dumps(body).encode(),
            {
                "Content-Type": "application/json",
                "User-Agent": "cod-exception-lab (+https://github.com/ssammuzz/cod-exception-lab)",
            },
        )
        if self.key:
            # If the server redirects to another address, the key does not go with it.
            request.add_unredirected_header("Authorization", f"Bearer {self.key}")
        start = self.clock()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                answer = json.load(response)
            text = answer["choices"][0]["message"]["content"]
            usage = answer["usage"]
            tokens = int(usage["prompt_tokens"]), int(usage["completion_tokens"])
        except TimeoutError:
            raise ModelError("the model took too long") from None
        except urllib.error.HTTPError as error:
            raise ModelError(f"the server answered {error.code}") from None
        except (OSError, ValueError, LookupError, TypeError):
            # The details could have the address or the key, so they are not repeated.
            raise ModelError("the server could not be used") from None
        if not isinstance(text, str):
            raise ModelError("the answer has no text")
        return Reply(text, *tokens, self.clock() - start)
