"""FM-STP-2026-001 SEC-04 / SEC-07 and user manual §5.6, without a model download."""
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from database import db
from frontend import pages


@pytest.fixture
def report(isolated_db, monkeypatch):
    vec = np.zeros(384, dtype=np.float32)
    vec[0] = 1
    monkeypatch.setattr(pages, "embedding_for", lambda *args: vec)
    rid = db.add_item("lost", "Lost wallet", "Black wallet with cards", "Wallets & Bags",
                      "Library", date.today(), None, "Sara", "sara@example.com", vec, "03000000001")
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30)
    at.session_state["manage_email"] = "sara@example.com"
    at.run()
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[5]).run()
    assert not at.exception
    return at, rid


def test_replace_phone_only_with_a_valid_new_number(report):
    at, rid = report
    key = f"new_phone_{rid}"
    for number in ("123", "03000000002"):
        at.text_input(key=key).input(number)
        next(b for b in at.button if "Save changes" in b.label).click().run()
        assert not at.exception
        if number == "123":
            assert any("exactly 11 digits" in e.value for e in at.error)
            assert db.get_item(rid)["contact_number"] == "03000000001"
    assert db.get_item(rid)["contact_number"] == "03000000002"
    assert not at.text_input(key=key).value


def test_open_report_requires_confirmation_to_delete(report):
    at, rid = report
    at.button(key=f"del_{rid}").click().run()
    at.button(key=f"no_{rid}").click().run()
    assert db.get_item(rid)["status"] == "open"
    at.button(key=f"del_{rid}").click().run()
    at.button(key=f"yes_{rid}").click().run()
    assert not at.exception
    assert db.get_item(rid) is None


def test_delete_dialog_rechecks_report_after_admin_resolution(report):
    at, rid = report
    fid = db.add_item("found", "Found wallet", "Dark wallet with cards", "Wallets & Bags",
                      "Library", date.today(), None, "Tom", "tom@example.com",
                      db.blob_to_vec(db.get_item(rid)["embedding"]), "03000000002")
    db.replace_pending_matches([(rid, fid, 0.8, 0.85)])
    at.button(key=f"del_{rid}").click().run()
    db.resolve_match(db.list_matches("pending")[0]["id"])
    at.button(key=f"yes_{rid}").click().run()
    assert not at.exception
    assert db.get_item(rid)["status"] == "resolved"
    assert len(db.list_matches("resolved")) == 1
