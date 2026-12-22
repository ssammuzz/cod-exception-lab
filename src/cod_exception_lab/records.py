"""Saves the details and messages of the orders, their reviews and who did what."""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, astuple, dataclass
from datetime import datetime

from psycopg import Connection
from psycopg.rows import class_row, dict_row

from cod_exception_lab.assistant import describe
from cod_exception_lab.orders import Author, Message, OrderDetails, OrderSnapshot
from cod_exception_lab.review import Recommendation
from cod_exception_lab.storage import full_events, only


class ContentConflictError(Exception):
    """The same key arrived twice with different content."""


@dataclass(frozen=True, slots=True)
class Review:
    review_id: int
    order_id: str
    fingerprint: str
    needs_review: bool
    reasons: list[str]
    summary: str
    model_use: str
    model: str
    input_tokens: int
    output_tokens: int
    seconds: float
    errors: list[str]
    created_at: datetime


def save_details(
    conn: Connection, order_id: str, details: OrderDetails, updated_at: datetime
) -> None:
    """The newest details win. An older version changes nothing."""
    values = (*astuple(details), updated_at)
    with conn.transaction():
        conn.execute(
            "INSERT INTO details VALUES (%s, %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT (order_id) DO UPDATE SET product = EXCLUDED.product,"
            " variant = EXCLUDED.variant, quantity = EXCLUDED.quantity,"
            " address = EXCLUDED.address, delivery_date = EXCLUDED.delivery_date,"
            " updated_at = EXCLUDED.updated_at WHERE details.updated_at < EXCLUDED.updated_at",
            (order_id, *values),
        )
        saved = only(
            conn.execute(
                "SELECT product, variant, quantity, address, delivery_date, updated_at"
                " FROM details WHERE order_id = %s",
                (order_id,),
            )
        )
        if saved[-1] == updated_at and saved != values:
            raise ContentConflictError("these details have the same time as other ones")


def save_message(
    conn: Connection, source: str, message_id: str, order_id: str, message: Message
) -> bool:
    """Return whether it is new. A repeated message changes nothing."""
    values = (order_id, str(message.author), message.sent_at, message.text)
    inserted = conn.execute(
        "INSERT INTO messages (source, message_id, order_id, author, sent_at, text)"
        " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        (source, message_id, *values),
    )
    if inserted.rowcount:
        return True
    saved = conn.execute(
        "SELECT order_id, author, sent_at, text FROM messages"
        " WHERE source = %s AND message_id = %s",
        (source, message_id),
    ).fetchone()
    if saved != values:
        raise ContentConflictError(f"{(source, message_id)} was already used with other content")
    return False


@contextmanager
def one_moment(conn: Connection) -> Iterator[None]:
    """Everything that is read inside belongs to the same moment, even if something arrives."""
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        yield


def read_snapshot(conn: Connection, order_id: str) -> OrderSnapshot | None:
    """Everything about one order, and nothing about the others."""
    events = full_events(conn, order_id)
    if not events:
        return None
    details = conn.execute(
        "SELECT product, variant, quantity, address, delivery_date"
        " FROM details WHERE order_id = %s",
        (order_id,),
    ).fetchone()
    messages = conn.execute(
        "SELECT author, sent_at, text FROM messages WHERE order_id = %s"
        " ORDER BY sent_at, received_at, source, message_id",
        (order_id,),
    ).fetchall()
    return OrderSnapshot(
        events,
        OrderDetails(*details) if details else None,
        [Message(Author(author), sent_at, text) for author, sent_at, text in messages],
    )


def fingerprint(order: OrderSnapshot) -> str:
    """Changes when anything that a review can look at changes."""
    content = json.dumps([asdict(order), describe(order)], default=str, sort_keys=True)
    return hashlib.sha256(content.encode()).hexdigest()


def last_review(conn: Connection, order_id: str) -> Review | None:
    with conn.cursor(row_factory=class_row(Review)) as cursor:
        cursor.execute(
            "SELECT * FROM reviews WHERE order_id = %s ORDER BY review_id DESC LIMIT 1",
            (order_id,),
        )
        return cursor.fetchone()


def save_review(
    conn: Connection, order_id: str, state: str, result: Recommendation, model: str
) -> tuple[Review, bool]:
    """Return the review, and whether it is new.

    If someone else reviewed the same state of the order first, that review is the one that counts.
    """
    replies = result.consultation.replies
    with conn.transaction(), conn.cursor(row_factory=class_row(Review)) as cursor:
        cursor.execute(
            "INSERT INTO reviews (order_id, fingerprint, needs_review, reasons, summary, model_use,"
            " model, input_tokens, output_tokens, seconds, errors)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT DO NOTHING RETURNING *",
            (
                order_id,
                state,
                result.needs_review,
                result.reasons,
                result.opinion.summary if result.opinion else "",
                result.model_use,
                model if replies or result.consultation.errors else "",
                sum(reply.input_tokens for reply in replies),
                sum(reply.output_tokens for reply in replies),
                sum(reply.seconds for reply in replies),
                result.consultation.errors,
            ),
        )
        if created := cursor.fetchone():
            return created, True
        cursor.execute(
            "SELECT * FROM reviews WHERE order_id = %s AND fingerprint = %s"
            " AND model_use NOT IN ('failed', 'over_limit')",
            (order_id, state),
        )
        return only(cursor), False


def tokens_today(conn: Connection) -> int:
    """What the model used in the last 24 hours."""
    [used] = only(
        conn.execute(
            "SELECT coalesce(sum(input_tokens + output_tokens), 0) FROM reviews"
            " WHERE created_at > now() - interval '24 hours'"
        )
    )
    return used


def save_decision(conn: Connection, review_id: int, decision: str, note: str, actor: str) -> int:
    [decision_id] = only(
        conn.execute(
            "INSERT INTO decisions (review_id, decision, note, decided_by)"
            " VALUES (%s, %s, %s, %s) RETURNING decision_id",
            (review_id, decision, note, actor),
        )
    )
    return decision_id


def audit(conn: Connection, actor: str, action: str, order_id: str, result: str) -> None:
    """Note who did what. It never has the text of a message, an address or a key."""
    conn.execute(
        "INSERT INTO audit_log (actor, action, order_id, result) VALUES (%s, %s, %s, %s)",
        (actor, action, order_id, result),
    )


def read_audit(conn: Connection, limit: int) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SELECT * FROM audit_log ORDER BY entry_id DESC LIMIT %s", (limit,))
        return cursor.fetchall()
