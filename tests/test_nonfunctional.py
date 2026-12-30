"""Non-functional checks that do not need the embedding model.

Covers the SRS NFRs owned by the automated-test work: NFR-SEC-003 (upload rules),
NFR-PRI-002 (repository isolation / fictional demo data), NFR-PRI-003 (limits disclosed),
NFR-REL-001 (report + vector written atomically) and NFR-REL-002 (temporary storage disclosed).
"""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from database import db
from utils import files

ROOT = Path(__file__).resolve().parent.parent


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buf, "PNG")
    return buf.getvalue()


class _Uploaded:
    def __init__(self, name, data):
        self.name = name
        self._data = data

    def getvalue(self):
        return self._data


# --------------------------------------------------------------- NFR-SEC-003
def test_nfr_sec_003_upload_is_validated_and_stored_under_random_name(isolated_db, monkeypatch, tmp_path):
    monkeypatch.setattr(files, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(files, "BASE_DIR", tmp_path)
    data = _png_bytes()

    path, err = files.save_image(_Uploaded("My Holiday Photo.PNG", data))
    assert err is None and path is not None
    stored = Path(path).name
    assert stored.endswith(".png")
    assert len(stored) == 36 and all(c in "0123456789abcdef" for c in stored[:32]), "name must be a random UUID"
    assert "holiday" not in stored.lower() and "My Holiday" not in stored
    assert (tmp_path / path).read_bytes() == data

    # wrong extension and content that is not a real image are rejected
    p, e = files.save_image(_Uploaded("photo.gif", data))
    assert p is None and "Unsupported image type" in e
    p, e = files.save_image(_Uploaded("fake.png", b"this is not an image"))
    assert p is None and "not a valid image" in e
    # oversized file is rejected before any write
    p, e = files.save_image(_Uploaded("huge.png", data + b"0" * (6 * 1024 * 1024)))
    assert p is None and "larger than 5 MB" in e


# --------------------------------------------------------------- NFR-PRI-002
def test_nfr_pri_002_data_and_uploads_are_gitignored_and_demo_data_is_fictional():
    lines = [line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()]
    assert "data/*.db" in lines and "uploads/*" in lines
    assert "!.streamlit/secrets.toml.example" in lines
    # no database file or uploaded image is present in the source tree
    assert not list((ROOT / "data").glob("*.db"))
    uploads = [p.name for p in (ROOT / "uploads").iterdir() if p.is_file()]
    assert uploads in ([], [".gitkeep"])

    from data.sample_data import SAMPLES

    assert len(SAMPLES) == 10
    for kind, name, desc, category, location, days, cname, email in SAMPLES:
        assert kind in {"lost", "found"}
        assert email.endswith("@example.com"), "demo emails must use the reserved example.com domain"
        assert " " not in email and "@" in email
    assert all(len(s) >= 8 for s in SAMPLES)


# --------------------------------------------------------------- NFR-PRI-003 / REL-002
def test_nfr_pri_003_and_rel_002_limits_are_disclosed_in_privacy_policy():
    text = (ROOT / "PRIVACY.md").read_text(encoding="utf-8")
    assert "EXIF" in text and "not removed" in text, "EXIF limitation must be stated"
    assert "no automatic deletion" in text and "retention period" in text, "retention limitation must be stated"
    assert "temporary storage" in text and "may be lost" in text, "temporary-disk limitation must be stated"
    assert "no backups" in text


# --------------------------------------------------------------- NFR-REL-001
def test_nfr_rel_001_report_and_vector_are_written_atomically(isolated_db):
    vec = np.ones(384, dtype=np.float32) / np.sqrt(384)

    # A failure inside the transaction rolls the report back: no row without a vector remains.
    with pytest.raises(RuntimeError):
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO items (kind,name,description,category,location,event_date,image_path,"
                "contact_name,contact_email,embedding,created_at,contact_number) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                ("lost", "Rolled back wallet", "A wallet with cards", "Wallets & Bags", "Lab", "2026-12-30",
                 None, "Sara", "sara@example.com", db._to_blob(vec), db._now(), "03000000001"),
            )
            raise RuntimeError("simulated failure before commit")
    assert db.count_items() == 0

    # A failure while serialising the vector happens before any row is inserted.
    with pytest.raises(Exception):
        db.add_item("lost", "Bad vector", "A wallet with cards", "Wallets & Bags", "Lab", "2026-12-30",
                    None, "Sara", "sara@example.com", object(), "03000000001")
    assert db.count_items() == 0

    # The normal path stores exactly one row that carries its 384-d vector.
    item_id = db.add_item("lost", "Good wallet", "A black leather wallet with cards", "Wallets & Bags", "Lab",
                          "2026-12-30", None, "Sara", "sara@example.com", vec, "03000000001")
    row = db.get_item(item_id)
    assert row is not None and row["embedding"] is not None
    stored = db.blob_to_vec(row["embedding"])
    assert stored.shape == (384,)
    assert np.allclose(stored, vec)
