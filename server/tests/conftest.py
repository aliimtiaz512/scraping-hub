"""Shared test setup.

The debug pacing exists so a human can follow a visible browser; a test suite has
no one watching, and paying 1.5s per interaction made the BidNet keyword tests
three seconds slower each the moment headed mode went on. Zeroed here rather than
stubbed per test, so a new test never silently inherits the delay — and so the
production default stays whatever `scraper.py` says it is.
"""

import os
import shutil
import sys
import tempfile

import pytest
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Before any `app` import: the suite must never read or write the developer's real
# database, and must pass on a PC with no server/.env. Environment variables win
# over that file. Set TEST_DATABASE_URL to run against a PostgreSQL test database.
_TEST_DIR = tempfile.mkdtemp(prefix="scraping-hub-tests-")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or (
    "sqlite:///" + os.path.join(_TEST_DIR, "test.db").replace(os.sep, "/")
)
os.environ["MYFLORIDA_ACC1_USERNAME"] = "test-user"
os.environ["MYFLORIDA_ACC1_PASSWORD"] = "test-password"


# SQLite has no JSONB, and numbers only plain INTEGER keys by itself.
@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(*_args, **_kw) -> str:
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_on_sqlite(*_args, **_kw) -> str:
    return "INTEGER"


@pytest.fixture(scope="session", autouse=True)
def _test_database():
    from app.db import engine, init_db

    init_db()
    yield
    engine.dispose()
    shutil.rmtree(_TEST_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
def _no_debug_pacing(monkeypatch):
    from app.scrapers.bidnet import scraper as bidnet

    monkeypatch.setattr(bidnet, "DEBUG_PAUSE_SECONDS", 0)


@pytest.fixture(autouse=True)
def _no_run_persistence(monkeypatch):
    """Runs a test creates stay in memory. `run_manager` writes every run through
    to the real run_state table, which the console's History reads — so without
    this each suite run added ~300 fake runs to the user's History."""
    from app.core import run_manager

    monkeypatch.setattr(run_manager, "_persist", lambda run: None)


@pytest.fixture(autouse=True)
def _no_signin_emails(monkeypatch):
    """Sign-ins in tests never email the real administrators (server/.env may list them)."""
    from app.config import settings

    monkeypatch.setattr(settings, "signin_alert_emails", "")


@pytest.fixture(autouse=True)
def _no_real_emails(monkeypatch):
    """No test reaches a real mail server, whatever server/.env sets up (Gmail or SES)."""
    from app.config import settings

    monkeypatch.setattr(settings, "recipient_emails", "")
