"""Two fixes from 9 Dec 2026.

1. A run the user stopped logged "[run …] failed" as an ERROR with a
   traceback: Stop closes the browser, and the step the worker was in fails.
   The console's live log showed that in red, though the run was "Stopped".
   Now such lines are INFO, without the traceback, marked "(after Stop)".
2. Unison's Filter By ("Posted Today") was lost to a dropped browser
   connection and the run read every open buy. It now retries once in a fresh
   browser before falling back to that.

    server/.venv/Scripts/python -m pytest server/tests/test_stopped_runs_and_unison_filter_retry.py
"""

import logging
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core import run_logs, run_manager  # noqa: E402

log = logging.getLogger("app.scrapers.test_portal")


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    monkeypatch.setattr(run_manager, "_persist", lambda run: None)
    run_logs.install()
    logging.getLogger().setLevel(logging.INFO)
    yield
    run_logs.unbind()


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.records = []

    def emit(self, record):
        self.records.append(record)


@pytest.fixture
def captured():
    handler = _Capture()
    logging.getLogger().addHandler(handler)
    yield handler.records
    logging.getLogger().removeHandler(handler)


def _fail(run_id):
    try:
        raise ConnectionRefusedError("[WinError 10061] refused")
    except ConnectionRefusedError:
        log.exception("[run %s] failed", run_id)


def test_a_stopped_runs_failure_is_logged_as_info_without_a_traceback(tmp_path, captured):
    run = run_manager.create_run("ridemetro", tmp_path, {})
    run_manager.update_run(run["run_id"], status="running")
    run_manager.request_stop(run["run_id"])
    run_logs.bind(run["run_id"])

    _fail(run["run_id"])

    record = captured[-1]
    assert record.levelno == logging.INFO and record.exc_info is None
    assert record.getMessage() == f"[run {run['run_id']}] failed (after Stop: ConnectionRefusedError)"
    tail = run_logs.tail(run["run_id"])[-1]
    assert tail["level"] == "INFO" and "after Stop" in tail["message"]


def test_a_real_failure_is_still_an_error_with_its_traceback(tmp_path, captured):
    run = run_manager.create_run("ridemetro", tmp_path, {})
    run_logs.bind(run["run_id"])

    _fail(run["run_id"])

    record = captured[-1]
    assert record.levelno == logging.ERROR and record.exc_info is not None
    assert "after Stop" not in record.getMessage()


# -- Unison: retry the Filter By in a fresh browser ------------------------------


def _unison(monkeypatch, applied: list[bool]):
    from app.scrapers.unison import runner

    calls = {"open": 0, "quit": 0}

    class Driver:
        def quit(self):
            calls["quit"] += 1

    class Scraper:
        def __init__(self):
            self.keywords_to_exclude, self.headless = [], True
            self.pages_scraped, self.expected_buys = 1, 0
            self.driver = Driver()

        def open_listing(self, filter_id="-1", page_size="100"):
            self.filter_applied = applied[calls["open"]]
            calls["open"] += 1
            return []

    monkeypatch.setattr(runner, "UnisonMarketplaceScraper", Scraper)
    monkeypatch.setattr(runner, "_verify_credentials", lambda run_id: None)
    monkeypatch.setattr(runner, "archive_run", lambda run_id: None)
    monkeypatch.setattr(runner, "notify_scrape_completion", lambda *a, **k: None)
    monkeypatch.setattr(runner.export, "save_bids", lambda run, records: len(records))
    monkeypatch.setattr(runner, "_save_run_row", lambda run_id: None)
    return runner, calls


def test_a_filter_that_did_not_take_is_retried_in_a_fresh_browser(monkeypatch, tmp_path):
    runner, calls = _unison(monkeypatch, applied=[False, True])
    run = run_manager.create_run("unison", tmp_path, {"filter_id": "1"})
    runner.execute_run(run["run_id"])

    assert calls["open"] == 2 and calls["quit"] >= 1
    assert not any("could not be applied" in e for e in run_manager.get_run(run["run_id"])["errors"])


def test_a_filter_that_fails_twice_is_still_reported(monkeypatch, tmp_path):
    runner, calls = _unison(monkeypatch, applied=[False, False])
    run = run_manager.create_run("unison", tmp_path, {"filter_id": "1"})
    runner.execute_run(run["run_id"])

    assert calls["open"] == 2
    assert any("could not be applied" in e for e in run_manager.get_run(run["run_id"])["errors"])
