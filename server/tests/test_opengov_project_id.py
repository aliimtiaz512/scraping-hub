"""OpenGov's Project ID reaches the database and the Excel.

The list grid has a Project ID column (it used to be on the CAPTCHA-guarded
detail page only). The scraper read it, but the Excel had no Project ID column
and the save took its fields from the Excel's columns, so every bid was stored
with project_id empty (live runs up to 7 Dec 2026).

    server/.venv/Scripts/python -m pytest server/tests/test_opengov_project_id.py
"""

import os
import sys
from types import SimpleNamespace

from openpyxl import load_workbook

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.scrapers.opengov import export  # noqa: E402
from app.scrapers.opengov.scraper import OpenGovScraper  # noqa: E402

# One grid row as the scraper reads it (live, 7 Dec 2026).
ROW = {
    "index": 0,
    "cells": {
        "Project Title": "Development of Affordable Housing at 1920 Rosemont Avenue",
        "Project ID": "IFB-060-3185402-SC",
        "Agency": "City of Example",
        "State": "CA",
        "Released": "12/01/2026",
        "Due / Time Left": "Dec 22, 202615 days",
    },
    "link": "https://vendor-portal.opengov.com/opportunities/123",
}


def _record(**extra):
    record = OpenGovScraper._record_from_row(ROW)
    record["detail_url"] = ROW["link"]
    record.update(extra)
    return record


def _sheet(path):
    return [list(r) for r in load_workbook(path).active.iter_rows(values_only=True)]


def test_the_grid_row_gives_a_project_id():
    assert _record()["project_id"] == "IFB-060-3185402-SC"


def test_the_excel_has_a_project_id_column_after_the_title(tmp_path):
    out = tmp_path / "opengov.xlsx"
    export.generate_excel_from_records([_record(decision="PASS")], out)
    header, row = _sheet(out)
    assert header[:2] == ["Project Title", "Project ID"]
    assert row[1] == "IFB-060-3185402-SC"


def test_the_excel_from_the_database_shows_the_id_from_raw_data(tmp_path):
    # A repeat ID is stored with the column empty; the Excel still shows it.
    stored = SimpleNamespace(
        project_id=None, project_title="Roof", organization="Town B",
        detail_url="https://x/1", raw_data={"project_id": "RFQ 5500", "decision": "PASS"},
    )
    out = tmp_path / "opengov.xlsx"
    export._write([stored], out)
    assert _sheet(out)[1][1] == "RFQ 5500"


class _FakeSession:
    def __init__(self):
        self.added = []

    def execute(self, *a, **k):
        pass

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def test_project_ids_are_saved_and_a_repeat_cannot_break_the_save(monkeypatch):
    session = _FakeSession()
    monkeypatch.setattr(export, "SessionLocal", lambda: session)
    records = [
        _record(project_id="RFQ 5500", organization="Town A"),
        _record(project_id="RFQ 5500", organization="Town B"),
        _record(project_id="IFB-7"),
    ]
    assert export.save_bids({"run_id": "r1"}, records) == 3
    assert [b.project_id for b in session.added] == ["RFQ 5500", None, "IFB-7"]
    assert session.added[1].raw_data["project_id"] == "RFQ 5500"
