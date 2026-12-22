import os

import psycopg
import pytest

from cod_exception_lab.storage import create_tables

TABLES = "events, orders, details, messages, reviews, decisions, audit_log"


@pytest.fixture(scope="session")
def database_url() -> str:
    """An empty database for tests. Every test deletes its contents."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("set TEST_DATABASE_URL to run the PostgreSQL tests")
    with psycopg.connect(url) as conn:
        create_tables(conn)
    return url


@pytest.fixture
def connect(database_url):
    """Open as many connections as the test needs."""
    opened = []

    def open_connection() -> psycopg.Connection:
        opened.append(psycopg.connect(database_url, autocommit=True))
        return opened[-1]

    open_connection().execute(f"TRUNCATE {TABLES}")
    yield open_connection
    for conn in opened:
        conn.close()


@pytest.fixture
def conn(connect):
    return connect()
