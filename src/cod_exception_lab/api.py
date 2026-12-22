"""HTTP API. Run it with ``uvicorn cod_exception_lab.api:app``."""

import json
import logging
import os
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, date
from functools import partial
from typing import Annotated, Any, Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg import Connection, OperationalError
from psycopg_pool import ConnectionPool
from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field

from cod_exception_lab import __version__, records, storage
from cod_exception_lab.access import Role, User, find_user, read_users
from cod_exception_lab.assistant import ChatServer, consult
from cod_exception_lab.classifier import EventConflictError, ExceptionCode
from cod_exception_lab.events import OrderEvent, OrderStatus
from cod_exception_lab.orders import Author, Message, OrderDetails
from cod_exception_lab.review import recommend

log = logging.getLogger("cod_exception_lab")


def _to_utc(value: AwareDatetime) -> AwareDatetime:
    try:
        return value.astimezone(UTC)
    except OverflowError:
        raise ValueError("the date is out of range") from None


def _printable(value: str) -> str:
    if not value.strip() or any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise ValueError("the text is empty or has control characters")
    return value


Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:#-]{1,100}$", examples=["evt-001"])]
Amount = Annotated[int, Field(strict=True, ge=0, lt=2**63, examples=[50_000])]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$", examples=["COP"])]
Moment = Annotated[AwareDatetime, AfterValidator(_to_utc)]
ShortText = Annotated[str, Field(max_length=200), AfterValidator(_printable)]
LongText = Annotated[str, Field(max_length=2_000), AfterValidator(_printable)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EventIn(Body):
    """One update about one order. Amounts use the smallest unit of the currency."""

    source: Id
    event_id: Id
    order_id: Id
    status: OrderStatus
    occurred_at: Moment
    agreed_amount: Amount
    agreed_currency: Currency
    charged_amount: Amount
    charged_currency: Currency
    stock: Annotated[int, Field(strict=True, ge=0, lt=2**31, examples=[1])]


class EventResult(BaseModel):
    order_id: str
    review: list[ExceptionCode]


class DetailsIn(Body):
    """What the store registered. The version with the newest ``updated_at`` is kept."""

    product: ShortText
    variant: ShortText
    quantity: Annotated[int, Field(strict=True, gt=0, lt=2**31, examples=[1])]
    address: ShortText
    delivery_date: date
    updated_at: Moment


class MessageIn(Body):
    source: Id
    message_id: Id
    order_id: Id
    author: Author
    sent_at: Moment
    text: LongText


class DecisionIn(Body):
    """What the person decided. It is only written down: nothing ships or gets cancelled."""

    decision: Literal["ship", "hold"]
    note: Annotated[str, Field(max_length=500)] = ""


class SavedEvent(BaseModel):
    source: str
    event_id: str
    status: OrderStatus
    occurred_at: AwareDatetime
    review: list[ExceptionCode]


class DetailsOut(BaseModel):
    product: str
    variant: str
    quantity: int
    address: str
    delivery_date: date


class MessageOut(BaseModel):
    author: Author
    sent_at: AwareDatetime
    text: str


class ReviewOut(BaseModel):
    """A recommendation. A person decides."""

    review_id: int
    order_id: str
    needs_review: bool
    reasons: list[str]
    summary: str
    model_use: str
    model: str
    input_tokens: int
    output_tokens: int
    seconds: float
    created_at: AwareDatetime


class OrderOut(BaseModel):
    order_id: str
    status: OrderStatus
    updated_at: AwareDatetime
    events: list[SavedEvent]
    details: DetailsOut | None
    messages: list[MessageOut]
    last_review: ReviewOut | None
    # False if something arrived after the review, so it has to be asked for again.
    review_is_current: bool


class DecisionOut(BaseModel):
    decision_id: int


class AuditEntry(BaseModel):
    entry_id: int
    at: AwareDatetime
    actor: str
    action: str
    order_id: str
    result: str


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    app.state.users = read_users(os.environ.get("API_KEYS", ""))
    if not app.state.users:
        raise RuntimeError("API_KEYS is not set, so nobody could use the API")
    app.state.model = _model()
    app.state.daily_tokens = int(os.environ.get("MODEL_DAILY_TOKENS", "200000"))
    # PostgreSQL returns every time in this zone. The rules and the model need the day of the
    # store: a message of 8 p.m. in Bogota is from the next day in UTC.
    zone = ZoneInfo(os.environ.get("TIME_ZONE") or "UTC").key
    connect = {"autocommit": True, "options": f"-c timezone={zone}"}
    with ConnectionPool(url, kwargs=connect, timeout=10) as pool:
        with pool.connection() as conn:
            storage.create_tables(conn)
        app.state.pool = pool
        yield


def _model() -> ChatServer | None:
    """The model is optional. Without it, the rules do all the work."""
    if not (url := os.environ.get("MODEL_URL")):
        return None
    return ChatServer(
        url,
        os.environ.get("MODEL_NAME", ""),
        os.environ.get("MODEL_KEY", ""),
        timeout=float(os.environ.get("MODEL_TIMEOUT", "60")),
        options=json.loads(os.environ.get("MODEL_OPTIONS") or "{}"),
    )


app = FastAPI(title="COD Exception Lab", version=__version__, lifespan=lifespan)


@app.middleware("http")
async def log_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """One line of JSON for each request, without its content."""
    request_id, start = uuid4().hex, time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    line = {
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "ms": round((time.perf_counter() - start) * 1000, 1),
    }
    log.info(json.dumps(line))
    return response


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, error: RequestValidationError) -> Response:
    """Say which field is wrong without repeating its value.

    FastAPI repeats it, and fails with a 500 when it is NaN or broken text.
    """
    detail = [{key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()]
    return Response(
        json.dumps({"detail": detail}),
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        media_type="application/json",
    )


@app.exception_handler(OperationalError)
def database_is_down(request: Request, error: OperationalError) -> Response:
    """Nothing was saved, so ask the sender to try again. Webhooks do."""
    log.error("the database did not answer: %s", type(error).__name__)
    return Response(
        json.dumps({"detail": "The database is not available. Try again."}),
        status.HTTP_503_SERVICE_UNAVAILABLE,
        headers={"Retry-After": "30"},
        media_type="application/json",
    )


def connection(request: Request) -> Iterator[Connection]:
    with request.app.state.pool.connection() as conn:
        yield conn


Database = Annotated[Connection, Depends(connection)]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def user_with(role: Role) -> Callable[..., User]:
    """The user of the key, if it has that role. No role includes another one."""

    def check(request: Request, credentials: Credentials) -> User:
        user = credentials and find_user(request.app.state.users, credentials.credentials)
        if not user:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "A valid key is needed",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if user.role != role:
            with request.app.state.pool.connection() as conn:
                records.audit(conn, user.name, f"{request.method} {_route(request)}", "", "denied")
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Only for the role {role}")
        return user

    return check


def _route(request: Request) -> str:
    """The path as it is declared, without the values that the person sent."""
    return getattr(request.scope.get("route"), "path", "unknown")


Store = Annotated[User, Depends(user_with(Role.STORE))]
Reviewer = Annotated[User, Depends(user_with(Role.REVIEWER))]
Auditor = Annotated[User, Depends(user_with(Role.AUDITOR))]
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown order"}}
CONFLICT: dict[int | str, dict[str, Any]] = {
    409: {"description": "The key was already used with different content"}
}


@app.post(
    "/events",
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": EventResult, "description": "The same event was already saved"},
        **CONFLICT,
    },
)
def receive_event(event: EventIn, response: Response, conn: Database, user: Store) -> EventResult:
    """Save an event and say why a person should review it, if there is a reason."""
    try:
        with conn.transaction():
            saved = storage.save_event(conn, OrderEvent(**event.model_dump()))
            if not saved.repeated:
                records.audit(conn, user.name, "save event", event.order_id, event.status)
    except EventConflictError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    if saved.repeated:
        response.status_code = status.HTTP_200_OK
    return EventResult(order_id=event.order_id, review=saved.review)


@app.put("/orders/{order_id}/details", status_code=204, responses=CONFLICT)
def receive_details(order_id: Id, body: DetailsIn, conn: Database, user: Store) -> None:
    """Save what the order says: product, units, address and date."""
    details = OrderDetails(**body.model_dump(exclude={"updated_at"}))
    try:
        with conn.transaction():
            records.save_details(conn, order_id, details, body.updated_at)
            records.audit(conn, user.name, "save details", order_id, "ok")
    except records.ContentConflictError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error


@app.post(
    "/messages",
    status_code=204,
    responses=CONFLICT,
)
def receive_message(body: MessageIn, conn: Database, user: Store) -> None:
    """Save a message about an order. Sending it again changes nothing."""
    message = Message(body.author, body.sent_at, body.text)
    try:
        with conn.transaction():
            if records.save_message(conn, body.source, body.message_id, body.order_id, message):
                records.audit(conn, user.name, "save message", body.order_id, body.author)
    except records.ContentConflictError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error


@app.get("/orders/{order_id}", responses=NOT_FOUND)
def read_order(order_id: Id, conn: Database, user: Reviewer) -> OrderOut:
    """The current status of an order, and everything behind it."""
    with records.one_moment(conn):
        snapshot = records.read_snapshot(conn, order_id)
        order = storage.get_order(conn, order_id)
        events = storage.get_events(conn, order_id)
        review = records.last_review(conn, order_id)
    if order is None or snapshot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown order")
    is_current = review is not None and review.fingerprint == records.fingerprint(snapshot)
    return OrderOut.model_validate(
        {
            "order_id": order_id,
            "status": order.status,
            "updated_at": order.updated_at,
            "events": events,
            "details": snapshot.details,
            "messages": snapshot.messages,
            "last_review": review,
            "review_is_current": is_current,
        },
        from_attributes=True,
    )


@app.post(
    "/orders/{order_id}/reviews",
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": ReviewOut, "description": "The order did not change since this review"},
        **NOT_FOUND,
    },
)
def review_order(order_id: Id, request: Request, response: Response, user: Reviewer) -> ReviewOut:
    """Say if a person should look at the order before it ships.

    The model is asked without holding a database connection. If it fails, the rules decide, and
    nothing that was already saved is lost.
    """
    state = request.app.state
    with state.pool.connection() as conn, records.one_moment(conn):
        order = records.read_snapshot(conn, order_id)
        last = records.last_review(conn, order_id)
        tokens = records.tokens_today(conn)
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown order")
    fingerprint = records.fingerprint(order)
    if last and last.fingerprint == fingerprint and last.model_use not in ("failed", "over_limit"):
        response.status_code = status.HTTP_200_OK
        return ReviewOut.model_validate(last, from_attributes=True)

    ask = partial(consult, state.model) if state.model else None
    result = recommend(order, ask, over_limit=tokens >= state.daily_tokens)

    with state.pool.connection() as conn, conn.transaction():
        name = state.model.name if state.model else ""
        review, is_new = records.save_review(conn, order_id, fingerprint, result, name)
        outcome = "review" if review.needs_review else "no review"
        records.audit(conn, user.name, "review order", order_id, f"{outcome}, {review.model_use}")
    if not is_new:
        response.status_code = status.HTTP_200_OK
    return ReviewOut.model_validate(review, from_attributes=True)


@app.post(
    "/orders/{order_id}/decisions",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "The order has no review, or it changed after it"}},
)
def decide(order_id: Id, body: DecisionIn, conn: Database, user: Reviewer) -> DecisionOut:
    """Write down what the person decided about the current review."""
    with records.one_moment(conn):
        order = records.read_snapshot(conn, order_id)
        review = records.last_review(conn, order_id)
    if not order or not review or review.fingerprint != records.fingerprint(order):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ask for a review of the order first")
    with conn.transaction():
        decision_id = records.save_decision(
            conn, review.review_id, body.decision, body.note, user.name
        )
        records.audit(conn, user.name, "decide", order_id, body.decision)
    return DecisionOut(decision_id=decision_id)


@app.get("/audit")
def read_audit(
    conn: Database, user: Auditor, limit: Annotated[int, Field(ge=1, le=1000)] = 100
) -> list[AuditEntry]:
    """The newest entries of the audit log."""
    return [AuditEntry(**entry) for entry in records.read_audit(conn, limit)]


@app.get("/health")
def health(request: Request, conn: Database) -> dict[str, str]:
    """Whether the service can work. It needs no key and says nothing about the orders."""
    conn.execute("SELECT 1")
    return {"database": "ok", "model": "set" if request.app.state.model else "off"}
