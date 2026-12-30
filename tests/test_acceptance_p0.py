"""SRS V1.0 P0 acceptance tests: AC-P0-01 .. AC-P0-16.

Each test name starts with the acceptance ID it proves. The execution record in
docs/p0-acceptance-test-record.md maps one-to-one to these tests. Tests use the
throw-away database from ``isolated_db`` and never touch the real data/uploads.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from ai import embedder
from ai import matcher
from ai.embedder import RECOVERY_HELP, ModelLoadError, item_text
from ai.matcher import combined_score, confidence_label, embedding_for, run_matching
from database import db
from utils import auth, files

REPO = Path(__file__).resolve().parent.parent
APP = str(REPO / "app.py")
PW = "acceptance-admin-pw-2026"
ADMIN_PAGE = 6

# Two descriptions of the same kind of wallet, worded differently on purpose.
LOST_WALLET = dict(
    name="Black leather wallet",
    desc="Slim black leather wallet with several bank cards, a student ID and some cash inside.",
    category="Wallets & Bags",
    loc="Central Library",
    cname="Sara Khan",
    email="sara@example.com",
    phone="03000000001",
)
FOUND_BILLFOLD = dict(
    name="Dark billfold",
    desc="Small dark-coloured leather billfold holding credit cards and a university identity card.",
    category="Wallets & Bags",
    loc="Main Library reading hall",
    cname="Tom Reed",
    email="tom@example.com",
    phone="03000000002",
)
FOUND_UMBRELLA = ("Red umbrella", "A large red umbrella with a wooden handle left by the entrance door.",
                  "Other", "Student Centre lobby", "Mia Chen", "mia@example.com", "03000000003")
FOUND_BOTTLE = ("Glass water bottle", "A transparent glass water bottle with a blue silicone sleeve.",
                "Other", "Gym reception", "Ben Lee", "ben@example.com", "03000000004")


# --------------------------------------------------------------- helpers
def _open(page_index=0, secrets=None, session=None):
    at = AppTest.from_file(APP, default_timeout=240)
    for key, value in (secrets or {}).items():
        at.secrets[key] = value
    for key, value in (session or {}).items():
        at.session_state[key] = value
    at.run()
    if page_index:
        at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[page_index]).run()
    return at


def _go(at, page_index):
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[page_index]).run()
    return at


def _no_secrets(monkeypatch):
    monkeypatch.setattr(auth, "_from_streamlit_secrets", lambda: None)


def _click(at, label_part, exact=False):
    hits = [b for b in at.button if (b.label == label_part if exact else label_part in b.label)]
    assert hits, f"no button matching {label_part!r}; have {[b.label for b in at.button]}"
    hits[0].click().run()
    return at


def _visible_text(at) -> str:
    """Every piece of text the user can actually read (widget input values excluded)."""
    parts: list[str] = []
    for attr in ("markdown", "caption", "error", "warning", "info", "success", "code",
                 "text", "subheader", "header", "title", "toast"):
        for el in getattr(at, attr, []) or []:
            value = getattr(el, "value", None)
            if value is not None:
                parts.append(re.sub(r"<[^>]+>", "", str(value)))
    for el in getattr(at, "metric", []) or []:
        parts.append(f"{getattr(el, 'label', '')} {getattr(el, 'value', '')}")
    for attr in ("dataframe", "table"):
        for el in getattr(at, attr, []) or []:
            value = getattr(el, "value", None)
            if value is not None:
                try:
                    parts.append(value.to_string())
                except Exception:  # pragma: no cover - defensive
                    parts.append(str(value))
    return "\n".join(parts)


def _errors(at) -> str:
    return "\n".join(str(e.value) for e in at.error)


def _form_key(at, kind, field):
    n = at.session_state[f"form_n_{kind}"] if f"form_n_{kind}" in at.session_state else 0
    return f"{kind}_{n}_{field}"


def _fill_report(at, kind="lost", **values):
    data = dict(LOST_WALLET if kind == "lost" else FOUND_BILLFOLD)
    data.update(values)
    at.text_input(key=_form_key(at, kind, "name")).input(data["name"])
    at.text_area(key=_form_key(at, kind, "desc")).input(data["desc"])
    at.selectbox(key=_form_key(at, kind, "category")).set_value(data["category"])
    at.text_input(key=_form_key(at, kind, "loc")).input(data["loc"])
    at.text_input(key=_form_key(at, kind, "cname")).input(data["cname"])
    at.text_input(key=_form_key(at, kind, "email")).input(data["email"])
    at.text_input(key=_form_key(at, kind, "phone")).input(data["phone"])
    return at


def _submit(at, kind="lost"):
    return _click(at, "Submit report")


def _add_report(kind, name, desc, category, location, cname, email, phone, embedding=None):
    return db.add_item(kind, name, desc, category, location, str(date.today()), None,
                       cname, email, embedding, phone)


def _unit_vector(seed=0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=384).astype(np.float32)
    return v / np.linalg.norm(v)


# ------------------------------------------------------- AC-P0-01 .. 05
def test_ac_p0_01_item_name_with_two_chars_is_rejected_and_input_kept(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    at = _open(1)
    _fill_report(at, name="ab")
    _submit(at)
    assert not at.exception
    assert "Item name must be at least 3 characters." in _errors(at)
    assert db.count_items() == 0, "an invalid report must not be written"
    assert at.text_input(key="lost_0_name").value == "ab", "typed values must be kept"
    assert at.text_input(key="lost_0_cname").value == "Sara Khan"


def test_ac_p0_02_description_with_five_chars_is_rejected_and_not_written(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    at = _open(1)
    _fill_report(at, desc="abcde")
    _submit(at)
    assert not at.exception
    assert "Description must be at least 10 characters" in _errors(at)
    assert db.count_items() == 0
    assert at.text_area(key="lost_0_desc").value == "abcde"


def test_ac_p0_03_email_without_at_and_com_is_rejected_with_format_hint(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    at = _open(1)
    _fill_report(at, email="abc123")
    _submit(at)
    assert not at.exception
    err = _errors(at)
    assert "Email must contain '@' and '.com'" in err
    assert db.count_items() == 0


def test_ac_p0_04_ten_digit_phone_is_rejected_with_11_digit_hint(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    at = _open(1)
    _fill_report(at, phone="0300123456")
    _submit(at)
    assert not at.exception
    assert "Contact number must be exactly 11 digits" in _errors(at)
    assert db.count_items() == 0


def test_ac_p0_05_tomorrow_date_is_rejected_as_future(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    at = _open(1)
    widget = at.date_input(key="lost_0_date")
    # The picker itself cannot go past today (tomorrow cannot be chosen in the UI)...
    assert str(widget.proto.max) == date.today().isoformat()
    # ...and the validation the form runs rejects a future date with a clear prompt.
    from utils.validation import validate_report
    tomorrow = date.today() + timedelta(days=1)
    errs = validate_report(LOST_WALLET["name"], LOST_WALLET["desc"], LOST_WALLET["category"],
                           LOST_WALLET["loc"], tomorrow, LOST_WALLET["cname"],
                           LOST_WALLET["email"], LOST_WALLET["phone"])
    assert "The date cannot be in the future." in errs
    assert db.count_items() == 0
    # A programmatic attempt to force tomorrow is clamped back to today by the widget, never stored as future.
    at.date_input(key="lost_0_date").set_value(tomorrow)
    at.run()
    assert at.date_input(key="lost_0_date").value == date.today()
    assert db.count_items() == 0


# ------------------------------------------------------------- AC-P0-06
def test_ac_p0_06_oversized_png_is_rejected_with_5mb_hint(isolated_db, monkeypatch, tmp_path):
    monkeypatch.setattr(files, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(files, "BASE_DIR", tmp_path)

    class Uploaded:
        name = "holiday_photo.png"

        def getvalue(self):
            return b"\x89PNG\r\n\x1a\n" + b"0" * (8 * 1024 * 1024)

    path, err = files.save_image(Uploaded())
    assert path is None
    assert "Image is larger than 5 MB." in err
    assert not (tmp_path / "uploads").exists() or not any((tmp_path / "uploads").iterdir())


# ------------------------------------------------------------- AC-P0-07
def test_ac_p0_07_valid_report_is_saved_embedded_shows_candidate_and_clears_form(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    at_found = _open(2)
    _fill_report(at_found, kind="found", **FOUND_BILLFOLD)
    _submit(at_found, "found")
    assert not at_found.exception, _errors(at_found)
    assert "submitted successfully. The form is cleared" in "\n".join(s.value for s in at_found.success)
    found = db.list_items("found")[0]
    assert found["embedding"] is not None
    assert len(db.blob_to_vec(found["embedding"])) == 384

    at = _open(1)
    _fill_report(at, **LOST_WALLET)
    _submit(at, "lost")
    assert not at.exception, _errors(at)
    assert db.count_items() == 2
    lost = db.list_items("lost")[0]
    assert lost["image_path"] is None
    assert lost["embedding"] is not None and len(db.blob_to_vec(lost["embedding"])) == 384
    assert db.get_item(lost["id"]) is not None

    matches = db.list_matches("pending", 0.60)
    pair = [m for m in matches if m["lost_id"] == lost["id"] and m["found_id"] == found["id"]]
    assert pair, "the similar found report should be returned as a candidate"
    assert pair[0]["score"] >= 0.60

    text = _visible_text(at)
    assert "Report #" in "\n".join(s.value for s in at.success)
    assert "potential match(es) found" in text
    assert "Dark billfold" in text and "Black leather wallet" in text

    # the form is cleared: a brand-new set of empty widgets is rendered
    assert at.text_input(key="lost_1_name").value == ""
    assert at.text_area(key="lost_1_desc").value == ""
    assert at.text_input(key="lost_1_email").value == ""
    assert at.text_input(key="lost_1_phone").value == ""


# ------------------------------------------------------------- AC-P0-08
def test_ac_p0_08_similar_pair_appears_in_both_candidate_views_with_consistent_score(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    at_found = _open(2)
    _fill_report(at_found, kind="found", **FOUND_BILLFOLD)
    _submit(at_found, "found")
    at_lost = _open(1)
    _fill_report(at_lost, **LOST_WALLET)
    _submit(at_lost, "lost")
    assert not at_lost.exception

    lost = db.list_items("lost")[0]
    found = db.list_items("found")[0]
    rows = [m for m in db.list_matches("pending", 0.0)
            if m["lost_id"] == lost["id"] and m["found_id"] == found["id"]]
    assert len(rows) == 1
    m = rows[0]
    assert m["score"] >= 0.60

    # score = semantic + bounded category/location bonus (recomputed independently)
    expected = combined_score(m["semantic"], True, matcher._location_similarity(lost["location"], found["location"]))
    assert m["score"] == pytest.approx(expected, abs=1e-6)
    label = confidence_label(m["score"])
    assert label in {"High", "Medium"}
    assert confidence_label(0.75) == "High" and confidence_label(0.7499) == "Medium"
    assert confidence_label(0.60) == "Medium" and confidence_label(0.5999) == "Low"

    # both directions: the new lost report lists the found one, and the shared
    # match record is what the found side sees in Match Results.
    assert any(x["found_id"] == found["id"] for x in db.list_matches("pending", 0.6)
               if x["lost_id"] == lost["id"])
    assert "potential match(es) found" in _visible_text(at_lost)
    at_results = _open(3)
    page = _visible_text(at_results)
    assert "Black leather wallet" in page and "Dark billfold" in page
    assert f"{label.upper()} CONFIDENCE" in page
    assert f"{int(round(m['score'] * 100))}%" in page
    assert f"Semantic similarity {m['semantic']:.0%}" in page


# ------------------------------------------------------------- AC-P0-09
def test_ac_p0_09_low_semantic_pair_is_dropped_even_with_max_metadata_bonus(isolated_db, monkeypatch):
    e1 = np.zeros(384, dtype=np.float32)
    e1[0] = 1.0
    e2 = np.zeros(384, dtype=np.float32)
    e2[0] = 0.25
    e2[1] = float(np.sqrt(1 - 0.25 ** 2))  # cosine(e1, e2) = 0.25 < 0.30
    _add_report("lost", "Lost wallet", "A wallet with cards inside", "Wallets & Bags",
                "Central Library", "Sara Khan", "sara@example.com", "03000000001", e1)
    _add_report("found", "Found umbrella", "A blue umbrella with a wooden handle", "Wallets & Bags",
                "Central Library", "Tom Reed", "tom@example.com", "03000000002", e2)
    # even a same category, identical place and the largest possible place bonus cannot lift it
    monkeypatch.setattr(matcher, "_location_similarity", lambda a, b: 1.0)
    assert combined_score(0.29, True, 1.0) == pytest.approx(0.29)
    assert combined_score(0.29, True, 1.0) < 0.30
    assert run_matching() == 0
    assert db.list_matches("pending", 0.0) == []
    assert db.list_matches("pending", 0.30) == []


# ------------------------------------------------------------- AC-P0-10
def test_ac_p0_10_threshold_slider_from_060_to_075_narrows_list_to_scores_above_075(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    e = _unit_vector(7)
    scores = [0.82, 0.70, 0.62, 0.55]
    rows = []
    for i in range(4):
        lid = _add_report("lost", f"Lost item {i}", f"Description of lost item number {i}",
                          "Electronics", "Lab 1", f"Owner {i}", f"owner{i}@example.com", f"0300000000{i}", e)
        fid = _add_report("found", f"Found item {i}", f"Description of found item number {i}",
                          "Electronics", "Lab 1", f"Finder {i}", f"finder{i}@example.com", f"0310000000{i}", e)
        rows.append((lid, fid, scores[i], scores[i]))
    db.replace_pending_matches(rows)

    at = _open(3)
    assert at.sidebar.slider[0].value == pytest.approx(0.60)
    text60 = _visible_text(at)
    assert "3 potential match(es)" in text60
    assert "Showing matches with similarity ≥ 60%" in text60
    assert all(f"Lost item {i}" in text60 for i in (0, 1, 2))
    assert "Lost item 3" not in text60  # 0.55 < 0.60

    at.sidebar.slider[0].set_value(0.75).run()
    assert not at.exception
    assert at.sidebar.slider[0].value == pytest.approx(0.75)
    text75 = _visible_text(at)
    assert "1 potential match(es)" in text75
    assert "Showing matches with similarity ≥ 75%" in text75
    assert "Lost item 0" in text75
    assert all(f"Lost item {i}" not in text75 for i in (1, 2, 3))
    remaining = [m["score"] for m in db.list_matches("pending", 0.75)]
    assert remaining == [0.82]
    assert all(s >= 0.75 for s in remaining)
    assert "82%" in text75


# ------------------------------------------------------------- AC-P0-11
def test_ac_p0_11_smart_search_ranks_by_meaning_without_keyword_overlap(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    seeds = [("Dark billfold", FOUND_BILLFOLD["desc"], "Wallets & Bags", "Main Library reading hall",
              "Tom Reed", "tom@example.com", "03000000002"), FOUND_UMBRELLA, FOUND_BOTTLE]
    for name, desc, cat, loc, cname, email, phone in seeds:
        vec = embedding_for(name, desc, cat)
        _add_report("found", name, desc, cat, loc, cname, email, phone, vec)
    query = "I lost my wallet, it is dark leather and holds my credit cards and student ID."
    stored = " ".join(i["name"] + " " + i["description"] for i in db.list_items()).lower()
    assert "wallet" not in stored and "student id" not in stored, "query head noun is absent from the dataset"

    at = _open(4)
    at.text_input[0].input(query)
    _click(at, "Search")
    assert not at.exception, _errors(at)
    text = _visible_text(at)
    assert "result(s) ranked by semantic similarity" in text
    expected = [r for r in matcher.semantic_search(query, "found") if r["similarity"] >= 0.2]
    assert expected and expected[0]["name"] == "Dark billfold"
    assert [r["similarity"] for r in expected] == sorted([r["similarity"] for r in expected], reverse=True)
    positions = [text.find(r["name"]) for r in expected]
    assert all(p >= 0 for p in positions)
    assert positions == sorted(positions), "cards must be rendered in descending similarity order"
    assert f"{int(round(expected[0]['similarity'] * 100))}%" in text

# ------------------------------------------------------------- AC-P0-12
def test_ac_p0_12_edit_own_report_updates_its_vector_and_matches_leaving_others_untouched(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    lost1 = _add_report("lost", LOST_WALLET["name"], LOST_WALLET["desc"], LOST_WALLET["category"],
                        LOST_WALLET["loc"], LOST_WALLET["cname"], LOST_WALLET["email"],
                        LOST_WALLET["phone"])
    found1 = _add_report("found", FOUND_BILLFOLD["name"], FOUND_BILLFOLD["desc"], FOUND_BILLFOLD["category"],
                         FOUND_BILLFOLD["loc"], FOUND_BILLFOLD["cname"], FOUND_BILLFOLD["email"],
                         FOUND_BILLFOLD["phone"])
    phone_lost = ("iPhone 13", "Blue iPhone 13 in a clear case with a cracked screen corner.", "Electronics",
                  "Bus Station", "Omar Ali", "omar@example.com", "03000000003")
    phone_found = ("Apple smartphone",
                   "Found a damaged Apple mobile phone, navy colour, transparent cover, screen shattered at the edge.",
                   "Electronics", "City Bus Terminal", "Lina Park", "lina@example.com", "03000000004")
    lost2 = _add_report("lost", *phone_lost)
    found2 = _add_report("found", *phone_found)
    # real model embeddings + real matcher
    for item in db.list_items():
        db.set_embedding(item["id"], embedding_for(item["name"], item["description"], item["category"]))
    run_matching()
    before = db.list_matches()
    assert any(m["lost_id"] == lost1 and m["found_id"] == found1 for m in before)
    assert any(m["lost_id"] == lost2 and m["found_id"] == found2 for m in before)
    vector_before = db.get_item(lost1)["embedding"]
    others_before = {i["id"]: i for i in db.list_items() if i["id"] != lost1}
    original = db.get_item(lost1)
    before_text = item_text(original["name"], original["description"], original["category"])

    at = _open(5)
    at.text_input[0].input("sara@example.com")
    _click(at, "Find reports")
    assert "1 report(s) for sara@example.com" in _visible_text(at)
    name_input = next(w for w in at.text_input if w.label == "Item name")
    name_input.input("Red canvas tote bag")
    at.text_area[0].input("Red canvas tote bag with a broken zipper and two spiral notebooks inside.")
    loc_input = next(w for w in at.text_input if w.label == "Location")
    loc_input.input("Engineering Building lobby")
    _click(at, "Save changes")
    assert not at.exception, _errors(at)
    assert "updated successfully" in _visible_text(at)

    edited = db.get_item(lost1)
    assert edited["name"] == "Red canvas tote bag"
    assert edited["contact_number"] == LOST_WALLET["phone"], "blank replacement must keep the number"
    assert edited["embedding"] != vector_before
    new_text = item_text(edited["name"], edited["description"], edited["category"])
    assert new_text != before_text
    stored_vec = db.blob_to_vec(edited["embedding"])
    expected_vec = embedding_for(edited["name"], edited["description"], edited["category"])
    cos = float(np.dot(stored_vec, expected_vec) / (np.linalg.norm(stored_vec) * np.linalg.norm(expected_vec)))
    assert cos == pytest.approx(1.0, abs=1e-4), "stored vector must be the re-embedding of the edited text"

    others_after = {i["id"]: i for i in db.list_items() if i["id"] != lost1}
    assert others_after == others_before, "editing one report must not touch any other report"
    after = db.list_matches()
    old_pair = next((m for m in after if m["lost_id"] == lost1 and m["found_id"] == found1), None)
    old_before = next(m for m in before if m["lost_id"] == lost1 and m["found_id"] == found1)
    assert old_pair is None or old_pair["semantic"] < old_before["semantic"] - 0.05, "the old pairing must be re-scored"
    a2 = next(m for m in after if m["lost_id"] == lost2 and m["found_id"] == found2)
    b2 = next(m for m in before if m["lost_id"] == lost2 and m["found_id"] == found2)
    assert (a2["semantic"], a2["score"], a2["status"]) == (b2["semantic"], b2["score"], b2["status"])


# ------------------------------------------------------------- AC-P0-13
def test_ac_p0_13_admin_stays_locked_when_no_password_configured_and_shows_setup_steps(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    at = _open(ADMIN_PAGE, session={"is_admin": True})  # even a stale admin session must be dropped
    assert not at.exception
    assert at.session_state["is_admin"] is False
    err = _errors(at)
    assert "No admin password is configured." in err
    text = _visible_text(at)
    assert "Admin access is locked" in text
    assert "ADMIN_PASSWORD" in text and "FINDMATE_ADMIN_PASSWORD" in text
    assert "secrets.toml" in text and "restart the app" in text.lower()
    # no password entry is offered at all, so no arbitrary password can unlock it
    assert len(at.text_input) == 0
    assert "Sign out of admin" not in text and "Mark as resolved" not in text


# ------------------------------------------------------------- AC-P0-14
def test_ac_p0_14_resolve_closes_case_and_reopening_both_reports_restores_matches(isolated_db, monkeypatch):
    e = _unit_vector(11)
    lid = _add_report("lost", "Lost wallet", "A black leather wallet with cards", "Wallets & Bags",
                      "Central Library", "Sara Khan", "sara@example.com", "03000000001", e)
    fid = _add_report("found", "Found wallet", "A dark leather wallet with cards", "Wallets & Bags",
                      "Central Library", "Tom Reed", "tom@example.com", "03000000002", e)
    monkeypatch.setattr(matcher, "_location_similarity", lambda a, b: 0.5)
    assert run_matching() == 1
    before = db.list_matches("pending", 0.6)
    assert len(before) == 1 and before[0]["score"] >= 0.6

    at = _open(ADMIN_PAGE, secrets={"ADMIN_PASSWORD": PW})
    at.text_input[0].input(PW)
    _click(at, "Sign in")
    assert not at.exception
    assert any("Mark as resolved" in b.label for b in at.button)
    _click(at, "Mark as resolved")
    yes = [b for b in at.button if "Yes, resolve" in b.label]
    assert yes, "resolve confirmation dialog should be shown"
    yes[0].click().run()
    assert not at.exception, _errors(at)

    assert db.list_matches("pending", 0.0) == []
    assert [m["status"] for m in db.list_matches()] == ["resolved"]
    assert db.get_item(lid)["status"] == "resolved" and db.get_item(fid)["status"] == "resolved"

    # SEC-07 / user manual §5.6: a resolved report is read-only, including deletion.
    manage = _open(5, session={"manage_email": "sara@example.com"})
    assert not manage.exception
    assert "This case is resolved" in _visible_text(manage)
    assert not any("Delete report" in b.label or "Save changes" in b.label for b in manage.button)

    # match results no longer show the closed case
    at_results = _open(3)
    page = _visible_text(at_results)
    assert "No potential matches" in page
    assert "Lost wallet" not in page

    # back in admin: reopen both reports (All reports tab -> Re-open report ID)
    at.number_input[0].set_value(lid)
    _click(at, "Re-open report")
    assert not at.exception, _errors(at)
    assert db.get_item(lid)["status"] == "open" and db.get_item(fid)["status"] == "resolved"
    assert not db.list_matches("pending")
    manage.run()
    assert any("Delete report" in b.label for b in manage.button)
    assert any("Save changes" in b.label for b in manage.button)
    # one side open is not enough for a pair; reopen the other report too
    at = _open(ADMIN_PAGE, secrets={"ADMIN_PASSWORD": PW}, session={"is_admin": True})
    at.number_input[0].set_value(fid)
    _click(at, "Re-open report")
    assert not at.exception, _errors(at)
    assert db.get_item(lid)["status"] == "open" and db.get_item(fid)["status"] == "open"
    restored = db.list_matches("pending", 0.6)
    assert len(restored) == 1
    assert (restored[0]["lost_id"], restored[0]["found_id"]) == (lid, fid)
    assert restored[0]["score"] == pytest.approx(before[0]["score"], abs=1e-6)
    assert "Lost wallet" in _visible_text(_open(3))


# ------------------------------------------------------------- AC-P0-15
def test_ac_p0_15_public_pages_never_expose_other_peoples_email_or_phone(isolated_db, monkeypatch):
    _no_secrets(monkeypatch)
    e = _unit_vector(13)
    people = [
        ("Sara Khan", "sara.private@example.com", "03000000001", "Black leather wallet", LOST_WALLET["desc"], "lost", "Wallets & Bags"),
        ("Tom Reed", "tom.private@example.com", "03000000002", "Dark billfold", FOUND_BILLFOLD["desc"], "found", "Wallets & Bags"),
        ("Omar Ali", "omar.private@example.com", "03000000003", "iPhone 13", "Blue iPhone 13 in a clear case with a cracked screen corner.", "lost", "Electronics"),
        ("Lina Park", "lina.private@example.com", "03000000004", "Apple smartphone", "Found a damaged Apple mobile phone, navy colour.", "found", "Electronics"),
    ]
    ids = {}
    for cname, email, phone, name, desc, kind, cat in people:
        ids[name] = _add_report(kind, name, desc, cat, "Central Library", cname, email, phone, e)
    db.replace_pending_matches([(ids["Black leather wallet"], ids["Dark billfold"], 0.8, 0.85),
                                (ids["iPhone 13"], ids["Apple smartphone"], 0.7, 0.75)])
    emails = [p[1] for p in people]
    phones = [p[2] for p in people]

    for page_index in (0, 1, 2, 3, 4):  # Dashboard, Lost, Found, Match Results, Smart Search
        at = _open(page_index)
        assert not at.exception, f"page {page_index}: {_errors(at)}"
        blob = _visible_text(at)
        for phone in phones:
            assert phone not in blob, f"phone leaked on page {page_index}"
        for email in emails:
            assert email not in blob, f"email leaked on page {page_index}"

    # Manage Reports: looking up Sara shows only her reports; no phones anywhere.
    at = _open(5)
    at.text_input[0].input("sara.private@example.com")
    _click(at, "Find reports")
    assert not at.exception
    # Include editable widget values: they are not part of the Markdown tree.
    blob = _visible_text(at) + "\n" + "\n".join(w.value for w in at.text_input)
    assert "1 report(s) for sara.private@example.com" in blob
    for phone in phones:
        assert phone not in blob
    for email in emails:
        if email != "sara.private@example.com":
            assert email not in blob
    # Admin stays locked without a configured password and shows no contacts.
    at_admin = _open(ADMIN_PAGE)
    blob = _visible_text(at_admin)
    for email in emails:
        assert email not in blob
    for phone in phones:
        assert phone not in blob


# ------------------------------------------------------------- AC-P0-16
def test_ac_p0_16_missing_model_cache_shows_reason_and_recovery_steps_and_resumes(isolated_db, monkeypatch, tmp_path):
    _no_secrets(monkeypatch)
    # (a) A fresh process with an empty, offline cache: startup cannot load the model and must
    #     raise ModelLoadError carrying the reason plus numbered recovery steps.
    env = dict(os.environ)
    env.update({
        "HF_HOME": str(tmp_path / "hf_home"),
        "HF_HUB_CACHE": str(tmp_path / "hf_hub_cache"),
        "SENTENCE_TRANSFORMERS_HOME": str(tmp_path / "st_home"),
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "PYTHONIOENCODING": "utf-8",
    })
    probe = """
import sys
sys.path.insert(0, r'%s')
from ai.embedder import get_model, ModelLoadError
try:
    get_model()
    print("RESULT=LOADED")
except ModelLoadError as exc:
    msg = str(exc)
    print("RESULT=HANDLED")
    print("HAS_RECOVERY=" + str("Recovery steps" in msg and "pip install -r requirements.txt" in msg))
    print(msg[:600])
""" % str(REPO)
    proc = subprocess.run([sys.executable, "-c", probe], cwd=str(REPO), env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    assert proc.returncode == 0, proc.stderr[-1500:]
    assert "RESULT=HANDLED" in proc.stdout, proc.stdout + proc.stderr[-800:]
    assert "HAS_RECOVERY=True" in proc.stdout

    # (b) In-process: simulate the same unavailable model through the app pages.
    real_get_model = embedder.get_model
    state = {"fail": True}

    def flaky_get_model():
        if state["fail"]:
            raise ModelLoadError("Simulated: model cache is empty and the download host is unreachable." + chr(10) + chr(10) + RECOVERY_HELP)
        return real_get_model()

    monkeypatch.setattr(embedder, "_model", None)
    monkeypatch.setattr(embedder, "get_model", flaky_get_model)

    # a found report that exists in storage without a vector yet (seeded directly)
    _add_report("found", FOUND_BILLFOLD["name"], FOUND_BILLFOLD["desc"], FOUND_BILLFOLD["category"],
                FOUND_BILLFOLD["loc"], "Tom Reed", "tom@example.com", "03000000002", None)

    at_report = _open(1)
    _fill_report(at_report, **LOST_WALLET)
    _submit(at_report)
    assert not at_report.exception
    assert db.count_items() == 1, "no half-written report may be stored when embedding fails"
    report_text = _visible_text(at_report)
    assert "Report not saved: the AI model could not be loaded." in report_text
    assert "Simulated: model cache is empty" in report_text
    assert "Recovery steps" in report_text and "pip install -r requirements.txt" in report_text
    assert "HTTPS_PROXY" in report_text and "restart the app" in report_text
    assert at_report.text_input(key="lost_0_name").value == LOST_WALLET["name"], "form content is kept for retry"

    at_search = _open(4)
    at_search.text_input[0].input("where is my dark leather billfold with credit cards")
    _click(at_search, "Search")
    assert not at_search.exception
    search_text = _visible_text(at_search)
    assert "The AI model could not be loaded." in search_text
    assert "Simulated: model cache is empty" in search_text and "Recovery steps" in search_text

    # other pages still work while the model is unavailable
    for page_index in (0, 2, 3, 5):
        other = _open(page_index)
        assert not other.exception, f"page {page_index}: {_errors(other)}"

    # (c) model becomes available again (no app restart): reporting and search resume.
    state["fail"] = False
    _click(at_search, "Search")
    assert not at_search.exception, _errors(at_search)
    recovered = _visible_text(at_search)
    assert "result(s) ranked by semantic similarity" in recovered
    assert FOUND_BILLFOLD["name"] in recovered

    _submit(at_report)
    assert not at_report.exception, _errors(at_report)
    assert "submitted successfully. The form is cleared" in "\n".join(s.value for s in at_report.success)
    assert db.count_items() == 2
    lost = db.list_items("lost")[0]
    assert lost["embedding"] is not None and len(db.blob_to_vec(lost["embedding"])) == 384
