"""Hosted mode: every browser gets its own private data. Run: .venv/bin/python tests/test_sessions.py"""
import os, sys, tempfile
from pathlib import Path

os.environ["FOUNDRY_DATA"] = tempfile.mkdtemp()
os.environ["FOUNDRY_SESSIONS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient  # noqa: E402
from api.main import app, BY_ID, DATA  # noqa: E402

A = {"X-Session": "a" * 32}
B = {"X-Session": "b" * 32}
SID = next(iter(BY_ID))


def test_two_visitors_do_not_see_each_others_data():
    with TestClient(app) as c:
        assert c.put("/profile", json={"name": "Asha"}, headers=A).status_code == 200
        assert c.get("/state", headers=A).json()["profile"]["name"] == "Asha"
        assert c.get("/state", headers=B).json()["profile"] is None
        assert (DATA / "sessions" / ("a" * 32) / "workspace.sqlite").exists()


def test_each_visitors_outreach_is_private():
    with TestClient(app) as c:
        c.put("/profile", json={"name": "Asha", "skills": ["Python"]}, headers=A)
        assert c.post(f"/outreach/{SID}/0/draft", json={}, headers=A).status_code == 200
        assert len(c.get("/outreach", headers=A).json()) == 1
        assert c.get("/outreach", headers=B).json() == []


def test_missing_or_bad_session_is_rejected():
    with TestClient(app) as c:
        assert c.get("/state").status_code == 400
        assert c.get("/state", headers={"X-Session": "../../etc"}).status_code == 400
        assert c.get("/state", headers={"X-Session": "short"}).status_code == 400


def test_health_needs_no_session():
    with TestClient(app) as c:
        assert c.get("/health").json() == {"ok": True}


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("PASS", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(1 if fails else 0)
