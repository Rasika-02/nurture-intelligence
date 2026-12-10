"""API tests (FastAPI TestClient). Uses a temporary database and profile copy so real data isn't touched."""
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="module")
def client(tmp_path_factory, monkeypatch_module=None):
    from fastapi.testclient import TestClient
    import backend.app.db as db
    import backend.app.service as service
    tmp = tmp_path_factory.mktemp("api")
    db.DB_PATH = tmp / "test.db"
    prof = tmp / "profile.md"
    shutil.copy(ROOT / "nurture-test-profile.md", prof)
    service.PROFILE_PATH = prof
    service.OUTPUTS = tmp / "outputs"
    service.UPLOADS = tmp / "uploads"
    import os
    os.environ["NURTURE_AS_OF"] = "2026-12-08"
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/api/health").json()
    assert r["status"] == "ok" and r["tenders"] == 8


def test_list_and_detail(client):
    items = client.get("/api/tenders").json()
    assert len(items) == 8 and all(i["decision"] for i in items)
    d = client.get("/api/tenders/GEM-2026-B-8300930").json()
    assert d["result"]["emd_amount_inr"]["value"] == 600000


def test_pdf_and_page_image(client):
    assert client.get("/api/tenders/GEM-2026-B-8300930/pdf").headers["content-type"] == "application/pdf"
    r = client.get("/api/tenders/GEM-2026-B-8300930/page/3.png", params={"q": "EMD Amount"})
    assert r.status_code == 200 and int(r.headers["x-highlights"]) >= 1


def test_upload_new_pdf(client):
    pdf = (ROOT / "bids" / "GEM-2026-B-8104097.pdf").read_bytes()
    r = client.post("/api/tenders/upload", files=[("files", ("new-bid.pdf", pdf, "application/pdf"))]).json()
    assert r[0]["decision"] == "need_more_info"
    assert client.get(f"/api/tenders/{r[0]['id']}/result").status_code == 200
    bad = client.post("/api/tenders/upload", files=[("files", ("x.pdf", b"not a pdf", "application/pdf"))]).json()
    assert "error" in bad[0]
    assert client.delete(f"/api/tenders/{r[0]['id']}").json()["ok"]


def test_profile_edit_changes_decision_and_history(client):
    p = client.get("/api/profile").json()
    lines = p["lines"]
    assert [l["id"] for l in lines] == [f"P{i}" for i in range(1, 14)]
    lines[10]["text"] = lines[10]["text"].replace("₹10 lakh", "₹20 lakh")
    r = client.put("/api/profile", json={"lines": lines, "comment": "test"}).json()
    pg = next(c for c in r["changes"] if c["id"] == "GEM-2026-B-8298688")
    assert pg["decision_before"] == "no_bid" and pg["decision_after"] != "no_bid"
    hist = client.get("/api/profile").json()["history"]
    assert hist[0]["comment"] == "test"
    r = client.post(f"/api/profile/restore/{hist[-1]['id']}").json()
    pg = next(c for c in r["changes"] if c["id"] == "GEM-2026-B-8298688")
    assert pg["decision_after"] == "no_bid"


def test_profile_ids_must_be_kept(client):
    lines = client.get("/api/profile").json()["lines"]
    lines[0]["id"] = "P99"
    assert client.put("/api/profile", json={"lines": lines}).status_code == 400


def test_reports(client):
    r = client.get("/api/reports/outputs.zip")
    assert r.status_code == 200 and r.content[:2] == b"PK"
