"""HTTP API. Run it with ``uvicorn cod_exception_lab.api:app``."""

import json
import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from psycopg import Connection
from psycopg_pool import ConnectionPool
from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field

from cod_exception_lab import storage
from cod_exception_lab.classifier import EventConflictError, ExceptionCode
from cod_exception_lab.events import OrderEvent, OrderStatus


def _to_utc(value: AwareDatetime) -> AwareDatetime:
    try:
        return value.astimezone(UTC)
    except OverflowError:
        raise ValueError("the date is out of range") from None


Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:#-]{1,100}$", examples=["evt-001"])]
Amount = Annotated[int, Field(strict=True, ge=0, lt=2**63, examples=[50_000])]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$", examples=["COP"])]
Moment = Annotated[AwareDatetime, AfterValidator(_to_utc)]


class EventIn(BaseModel):
    """One update about one order. Amounts use the smallest unit of the currency."""

    model_config = ConfigDict(extra="forbid")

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


class SavedEvent(BaseModel):
    source: str
    event_id: str
    status: OrderStatus
    occurred_at: AwareDatetime
    review: list[ExceptionCode]


class OrderOut(BaseModel):
    order_id: str
    status: OrderStatus
    updated_at: AwareDatetime
    events: list[SavedEvent]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    with ConnectionPool(url, kwargs={"autocommit": True}) as pool:
        with pool.connection() as conn:
            storage.create_tables(conn)
        app.state.pool = pool
        yield


app = FastAPI(title="COD Exception Lab", version="0.1.0", lifespan=lifespan)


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


def connection(request: Request) -> Iterator[Connection]:
    with request.app.state.pool.connection() as conn:
        yield conn


Database = Annotated[Connection, Depends(connection)]


@app.post(
    "/events",
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": EventResult, "description": "The same event was already saved"},
        409: {"description": "The key was already used with different content"},
    },
)
def receive_event(event: EventIn, response: Response, conn: Database) -> EventResult:
    """Save an event and say why a person should review it, if there is a reason."""
    try:
        saved = storage.save_event(conn, OrderEvent(**event.model_dump()))
    except EventConflictError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    if saved.repeated:
        response.status_code = status.HTTP_200_OK
    return EventResult(order_id=event.order_id, review=saved.review)


@app.get("/orders/{order_id}", responses={404: {"description": "Unknown order"}})
def read_order(order_id: Id, conn: Database) -> OrderOut:
    """The current status of an order and the events behind it."""
    # One snapshot, so the status always matches the list of events.
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        order = storage.get_order(conn, order_id)
        events = storage.get_events(conn, order_id)
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown order")
    return OrderOut(
        order_id=order.order_id, status=order.status, updated_at=order.updated_at, events=events
    )
