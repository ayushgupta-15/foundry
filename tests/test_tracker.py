"""Tracker API tests on a throwaway data dir. Run: .venv/bin/python tests/test_tracker.py"""
import os, sys, tempfile
from pathlib import Path

os.environ["FOUNDRY_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient  # noqa: E402
from api.main import app, BY_ID, db  # noqa: E402
from contextlib import closing  # noqa: E402
import json  # noqa: E402

SID = next(iter(BY_ID))


def seed(c):
    with closing(db()) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO outreach (id,startup_id,founder_idx,subject,body,status,method,events,created,updated) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?)", (f"{SID}:0", SID, 0, "s", "b", "Local preview", "t", "[]", "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"))


def test_flow():
    with TestClient(app) as c:
        seed(c)
        r = c.put(f"/outreach/{SID}/0/status", json={"status": "Contacted", "note": "sent from Gmail"}).json()
        assert r["follow_up"]  # defaulted
        assert c.put(f"/outreach/{SID}/0/status", json={"status": "Draft"}).status_code == 422
        assert c.put(f"/outreach/{SID}/0/status", json={"status": "Contacted", "follow_up": "tomorrow"}).status_code == 422
        c.put(f"/outreach/{SID}/0/status", json={"status": "Contacted", "follow_up": "2020-01-01"})
        row = c.get("/outreach").json()[0]
        assert row["overdue"] and c.get("/state").json()["due"] == 1
        c.put(f"/outreach/{SID}/0/status", json={"status": "Replied", "note": "asked for CV"})
        row = c.get("/outreach").json()[0]
        assert not row["overdue"] and row["follow_up"] == "" and "asked for CV" in row["events"][-1]["text"]
        assert c.put(f"/outreach/{SID}/9/status", json={"status": "Replied"}).status_code == 404


if __name__ == "__main__":
    test_flow(); print("PASS test_flow")
