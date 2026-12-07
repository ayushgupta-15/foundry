import contextvars
import json
import os
import re
import smtplib
import sqlite3
import time
from contextlib import asynccontextmanager, closing
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints

from . import background, cv, emailfind, emailgen, llm, verify
from .matching import Index, full_bio
from .people import PeopleIndex

ROOT = Path(__file__).parent
DATA = Path(os.environ.get("FOUNDRY_DATA", ROOT.parent / ".data"))
STARTUPS = json.loads((ROOT / "startups.json").read_text())
BY_ID = {s["id"]: s for s in STARTUPS}
INDEX = Index(STARTUPS)
PEOPLE = PeopleIndex(STARTUPS, INDEX)
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)]
STATUSES = ["Draft", "Test sent", "Local preview", "Contacted", "Replied", "Meeting booked", "Not interested", "Follow-up due", "Closed"]
ACTIVE = ("Contacted", "Follow-up due")  # still waiting on them: these can become overdue
FOLLOW_UP_DAYS = 5


class Answers(BaseModel):
    """The 'few answers': what the person wants, in their own words."""
    looking_for: list[str] = Field(default_factory=list, max_length=4)   # internship / full-time / contract
    stage: str = "any"                                                    # early / growth / scaled / any
    location: str = Field("", max_length=120)
    goal: str = Field("", max_length=400)


class Profile(BaseModel):
    name: Short
    email: str = ""
    phone: str = ""
    links: list[str] = Field(default_factory=list, max_length=6)
    # flat views: what matching and email generation read
    education: list[str] = Field(default_factory=list, max_length=12)
    experience: list[str] = Field(default_factory=list, max_length=20)
    skills: list[str] = Field(default_factory=list, max_length=60)
    interests: list[str] = Field(default_factory=list, max_length=20)
    highlights: list[str] = Field(default_factory=list, max_length=30)
    companies: list[str] = Field(default_factory=list, max_length=12)
    # structured facts with evidence: what the Profile page shows and the user corrects
    roles: list[dict] = Field(default_factory=list, max_length=12)
    education_items: list[dict] = Field(default_factory=list, max_length=8)
    projects: list[dict] = Field(default_factory=list, max_length=10)
    skills_items: list[dict] = Field(default_factory=list, max_length=80)
    interests_items: list[dict] = Field(default_factory=list, max_length=20)
    answers: Answers = Field(default_factory=Answers)


class Draft(BaseModel):
    subject: Short
    body: Body


class Status(BaseModel):
    status: str
    note: str = Field("", max_length=500)
    follow_up: str = ""  # YYYY-MM-DD, optional


SESSIONS = os.environ.get("FOUNDRY_SESSIONS") == "1"  # hosted mode: every browser gets its own private data
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{16,64}")
SESSION_MAX_AGE = 2 * 24 * 3600  # hosted: private data is deleted after two days
_session = contextvars.ContextVar("session", default="")

SCHEMA = """
    CREATE TABLE IF NOT EXISTS profile (id INTEGER PRIMARY KEY, content TEXT);
    CREATE TABLE IF NOT EXISTS verified (id TEXT PRIMARY KEY, at TEXT);
    CREATE TABLE IF NOT EXISTS outreach (
        id TEXT PRIMARY KEY, startup_id TEXT, founder_idx INTEGER, subject TEXT, body TEXT,
        status TEXT, method TEXT, events TEXT, created TEXT, updated TEXT);
"""


def data_dir():
    """Where this request's data lives: the shared folder locally, a private folder per browser when hosted."""
    d = DATA / "sessions" / _session.get() if SESSIONS else DATA
    d.mkdir(parents=True, exist_ok=True)
    return d


def db():
    c = sqlite3.connect(data_dir() / "workspace.sqlite", timeout=10)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    if "follow_up" not in [r[1] for r in c.execute("PRAGMA table_info(outreach)")]:
        c.execute("ALTER TABLE outreach ADD COLUMN follow_up TEXT DEFAULT ''")
    return c


def prune_sessions():
    root = DATA / "sessions"
    if not root.exists():
        return
    for d in root.iterdir():
        if d.is_dir() and time.time() - d.stat().st_mtime > SESSION_MAX_AGE:
            for f in sorted(d.rglob("*"), reverse=True):
                f.unlink() if f.is_file() else f.rmdir()
            d.rmdir()


@asynccontextmanager
async def lifespan(app):
    DATA.mkdir(parents=True, exist_ok=True)
    if SESSIONS:
        prune_sessions()
    yield


app = FastAPI(title="Foundry", lifespan=lifespan)


@app.middleware("http")
async def session_middleware(request: Request, call_next):
    if SESSIONS and request.url.path != "/health":
        sid = request.headers.get("x-session", "")
        if not SESSION_ID.fullmatch(sid):
            return JSONResponse({"detail": "Missing session. Reload the page."}, status_code=400)
        _session.set(sid)
    return await call_next(request)


@app.get("/health")
def health():
    return {"ok": True}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_profile(conn):
    row = conn.execute("SELECT content FROM profile WHERE id=1").fetchone()
    return json.loads(row[0]) if row else None


def need_profile(conn):
    p = get_profile(conn)
    if not p:
        raise HTTPException(400, "Save your profile first.")
    return p


def public_founder(f, i):
    return {"idx": i, "name": f["name"], "title": f["title"], "bio": f["bio"],
            "linkedin": f["linkedin"], "twitter": f["twitter"]}


def card(s, m=None):
    return {"id": s["id"], "company": s["company"], "one_liner": s["one_liner"], "batch": s["batch"],
            "industry": s["industry"], "subindustry": s["subindustry"], "tags": s["tags"][:5],
            "team_size": s["team_size"], "hiring": s["hiring"], "location": s["location"],
            "website": s["website"], "founders": [public_founder(f, i) for i, f in enumerate(s["founders"])],
            "why_work_here": s["why_work_here"], "match": m}


def log_event(events, text):
    events = json.loads(events or "[]")
    events.append({"at": now(), "text": text})
    return json.dumps(events)


@app.get("/state")
def state():
    with closing(db()) as conn:
        user = get_profile(conn)
        counts = {r[0]: r[1] for r in conn.execute("SELECT status, COUNT(*) FROM outreach GROUP BY status")}
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        due = conn.execute("SELECT COUNT(*) FROM outreach WHERE follow_up!='' AND follow_up<=? AND status IN ('Contacted','Follow-up due')", (today,)).fetchone()[0]
    return {"profile": user, "counts": counts, "due": due, "statuses": STATUSES,
            "smtp": bool(os.getenv("TEST_INBOX") and os.getenv("SMTP_HOST")),
            "llm": {"available": llm.available(), "model": llm.MODEL},
            "database": {"startups": len(STARTUPS), "founders": sum(len(s["founders"]) for s in STARTUPS),
                         "hiring": sum(s["hiring"] for s in STARTUPS)}}


@app.post("/resume")
async def resume(request: Request):
    from pypdf import PdfReader
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > 2_000_000:
            raise HTTPException(413, "Choose a file smaller than 2 MB.")
    try:
        if content.startswith(b"%PDF"):
            text = "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(content)).pages[:4])
        else:
            text = content.decode("utf-8")
        if not text.strip() or "\x00" in text:
            raise ValueError()
    except Exception:
        raise HTTPException(422, "Use a text-based PDF or UTF-8 text file, or paste your background.")
    text = text.strip()[:12000]
    return {"text": text, "facts": cv.extract(text)}


class RawText(BaseModel):
    text: Body


@app.post("/profile/extract")
def extract(data: RawText):
    return cv.extract(data.text)


@app.put("/profile")
def save_profile(data: Profile):
    d = data.model_dump()
    if d["roles"] or d["education_items"] or d["skills_items"] or d["interests_items"] or d["projects"]:
        d.update(cv.flat_views(d["roles"], d["education_items"], d["projects"], d["skills_items"], d["interests_items"]))
    with closing(db()) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO profile VALUES (1,?)", (json.dumps(d),))
    return {"saved": True, "derived": {k: d[k] for k in ("skills", "interests", "companies")}}


@app.get("/matches")
def matches(q: str = "", hiring: bool = False, limit: int = 60):
    with closing(db()) as conn:
        user = need_profile(conn)
    ranked = INDEX.rank(user)
    out = []
    for m in ranked:
        s = BY_ID[m["id"]]
        if hiring and not s["hiring"]:
            continue
        if q and q.lower() not in " ".join([s["company"], s["one_liner"], *s["tags"], s["industry"]]).lower():
            continue
        out.append(card(s, m))
    return {"total": len(out), "items": out[:limit]}


@app.get("/people")
def people(q: str = "", hiring: bool = False, bio_only: bool = False, confirmed_only: bool = False, limit: int = 60):
    with closing(db()) as conn:
        user = need_profile(conn)
        contacted = {r["id"]: r["status"] for r in conn.execute("SELECT id, status FROM outreach")}
        manual = {r[0] for r in conn.execute("SELECT id FROM verified")}
    items = []
    for p in PEOPLE.rank(user):
        if hiring and not p["hiring"]:
            continue
        if bio_only and not p["has_bio"]:
            continue
        if q and q.lower() not in " ".join([p["name"], p["company"], p["one_liner"], p["title"]]).lower():
            continue
        p["outreach_status"] = contacted.get(p["id"])
        p["verification"] = verify.assess(BY_ID[p["startup_id"]], BY_ID[p["startup_id"]]["founders"][p["idx"]], p["id"] in manual)
        if confirmed_only and p["verification"]["level"] != "confirmed":
            continue
        items.append(p)
    return {"total": len(items), "items": items[:limit]}


@app.get("/person/{sid}/{idx}")
def person(sid: str, idx: int):
    s = BY_ID.get(sid)
    if not s or not 0 <= idx < len(s["founders"]):
        raise HTTPException(404, "Unknown person.")
    f = s["founders"][idx]
    with closing(db()) as conn:
        user = get_profile(conn)
        row = conn.execute("SELECT status FROM outreach WHERE id=?", (oid(sid, idx),)).fetchone()
        is_manual = bool(conn.execute("SELECT 1 FROM verified WHERE id=?", (f"{sid}:{idx}",)).fetchone())
    mine = next((p for p in PEOPLE.rank(user) if p["id"] == f"{sid}:{idx}"), None) if user else None
    return {
        "id": f"{sid}:{idx}", "startup_id": sid, "idx": idx, "name": f["name"], "title": f["title"],
        "linkedin": f["linkedin"], "twitter": f["twitter"], "bio": full_bio(f),
        "verification": verify.assess(s, f, is_manual),
        "background": background.build(f, s, PEOPLE.employer_names),
        "match": ({"pct": mine["match_pct"], "reasons": mine["reasons"]} if mine else None),
        "company": {"id": sid, "name": s["company"], "one_liner": emailgen.clean_oneliner(s["one_liner"], 150), "description": s["description"][:600],
                    "tags": s["tags"][:6], "batch": s["batch"], "team_size": s["team_size"], "hiring": s["hiring"],
                    "location": s["location"], "website": s["website"], "source_url": s["yc_url"],
                    "why_work_here": s["why_work_here"]},
        "cofounders": [{"idx": i, "name": x["name"], "title": x["title"]} for i, x in enumerate(s["founders"]) if i != idx],
        "outreach_status": row["status"] if row else None,
    }


@app.put("/person/{sid}/{idx}/verify")
def mark_verified(sid: str, idx: int, undo: bool = False):
    """The user opened this person's public profile themselves and confirms they are real and at this company."""
    s = BY_ID.get(sid)
    if not s or not 0 <= idx < len(s["founders"]):
        raise HTTPException(404, "Unknown person.")
    with closing(db()) as conn, conn:
        if undo:
            conn.execute("DELETE FROM verified WHERE id=?", (f"{sid}:{idx}",))
        else:
            conn.execute("INSERT OR REPLACE INTO verified VALUES (?,?)", (f"{sid}:{idx}", now()))
    return {"manual": not undo}


@app.get("/startups/{sid}")
def startup(sid: str):
    s = BY_ID.get(sid)
    if not s:
        raise HTTPException(404, "Unknown startup.")
    with closing(db()) as conn:
        user = get_profile(conn)
        outreach = {r["founder_idx"]: dict(r) for r in
                    conn.execute("SELECT * FROM outreach WHERE startup_id=?", (sid,))}
    m = next((x for x in INDEX.rank(user) if x["id"] == sid), None) if user else None
    return {**card(s, m), "description": s["description"], "yc_url": s["yc_url"], "year_founded": s["year_founded"],
            "company_linkedin": s["company_linkedin"], "source": s["source"],
            "outreach": {str(k): {"status": v["status"], "id": v["id"]} for k, v in outreach.items()}}


def person_for(user, sid, idx):
    return next(p for p in PEOPLE.rank(user) if p["id"] == f"{sid}:{idx}")


def with_hook(row, user, s, idx):
    hook = emailgen.pick_hook(person_for(user, s["id"], idx))
    row["hook"] = ({"kind": hook["kind"], "text": hook["text"], "evidence": hook.get("evidence", "")} if hook else
                   {"kind": "company", "text": f"No shared school, employer or topic found, so it opens with {s['company']}.", "evidence": ""})
    return row


def oid(sid, idx):
    return f"{sid}:{idx}"


@app.post("/outreach/{sid}/{idx}/draft")
def compose(sid: str, idx: int, regenerate: bool = False):
    s = BY_ID.get(sid)
    if not s or not 0 <= idx < len(s["founders"]):
        raise HTTPException(404, "Unknown founder.")
    with closing(db()) as conn, conn:
        user = need_profile(conn)
        existing = conn.execute("SELECT * FROM outreach WHERE id=?", (oid(sid, idx),)).fetchone()
        if existing and not regenerate:
            return with_hook(dict(existing), user, s, idx)
        if existing and existing["status"] != "Draft":
            raise HTTPException(409, "This message was already handled; it can no longer be regenerated.")
        m = person_for(user, sid, idx)
        d = emailgen.generate(user, s, s["founders"][idx], m)
        t = now()
        conn.execute("INSERT OR REPLACE INTO outreach (id,startup_id,founder_idx,subject,body,status,method,events,created,updated) VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (oid(sid, idx), sid, idx, d["subject"], d["body"], "Draft", d["method"],
                      log_event("[]", f"Draft created ({d['method']})"), t, t))
        return with_hook(dict(conn.execute("SELECT * FROM outreach WHERE id=?", (oid(sid, idx),)).fetchone()), user, s, idx)


@app.post("/outreach/{sid}/{idx}/check")
def check(sid: str, idx: int, data: Draft):
    """Live fact check of whatever the user has typed: names/numbers not found in their profile or the person's record."""
    s = BY_ID.get(sid)
    if not s or not 0 <= idx < len(s["founders"]):
        raise HTTPException(404, "Unknown founder.")
    with closing(db()) as conn:
        user = need_profile(conn)
    return {"flags": emailgen.fact_check(data.subject + "\n" + data.body, user, s, s["founders"][idx]),
            "words": len(data.body.split())}


@app.get("/outreach/{sid}/{idx}/inbox")
def inbox(sid: str, idx: int):
    """What the test send produced (the in-app test inbox)."""
    f = data_dir() / "outbox" / f"{sid}-{idx}.eml"
    if not f.exists():
        raise HTTPException(404, "Nothing has been test-sent for this person yet.")
    from email import message_from_bytes, policy
    m = message_from_bytes(f.read_bytes(), policy=policy.default)
    return {"to": str(m["To"]), "from": str(m["From"]), "subject": str(m["Subject"]),
            "body": m.get_body(("plain",)).get_content(), "delivered": f.with_suffix(".sent").exists()}


@app.put("/outreach/{sid}/{idx}")
def edit(sid: str, idx: int, data: Draft):
    with closing(db()) as conn, conn:
        changed = conn.execute("UPDATE outreach SET subject=?,body=?,updated=? WHERE id=? AND status='Draft'",
                               (data.subject, data.body, now(), oid(sid, idx)))
        if not changed.rowcount:
            raise HTTPException(409, "Only an existing, unsent draft can be edited.")
    return {"saved": True}


@app.post("/outreach/{sid}/{idx}/test-send")
def test_send(sid: str, idx: int, data: Draft):
    if "\n" in data.subject or "\r" in data.subject:
        raise HTTPException(422, "Use a single-line subject.")
    with closing(db()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT status, events FROM outreach WHERE id=?", (oid(sid, idx),)).fetchone()
        if not row or row["status"] != "Draft":
            raise HTTPException(409, "This draft is unavailable for sending.")
        inbox, host = os.getenv("TEST_INBOX"), os.getenv("SMTP_HOST")
        if bool(inbox) != bool(host):
            raise HTTPException(503, "Set both TEST_INBOX and SMTP_HOST to enable delivery.")
        msg = EmailMessage()
        mine = (get_profile(conn) or {}).get("email") or ""
        msg["To"] = inbox or mine or "preview@localhost"  # recipient is fixed server-side: never a real founder
        msg["From"] = os.getenv("SMTP_FROM") or inbox or "foundry@localhost"
        msg["Subject"] = data.subject
        msg.set_content(data.body)
        outbox = data_dir() / "outbox"
        outbox.mkdir(exist_ok=True)
        (outbox / f"{sid}-{idx}.eml").write_bytes(msg.as_bytes())
        if host:
            try:
                with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=8) as mail:
                    mail.starttls()
                    if os.getenv("SMTP_USER"):
                        mail.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
                    mail.send_message(msg)
            except (OSError, smtplib.SMTPException, KeyError, ValueError):
                raise HTTPException(502, "SMTP delivery failed. Check your test mailbox settings.")
            (outbox / f"{sid}-{idx}.sent").write_text("delivered")
            status = "Test sent"
        else:
            status = "Local preview"
        conn.execute("UPDATE outreach SET subject=?,body=?,status=?,events=?,updated=? WHERE id=?",
                     (data.subject, data.body, status, log_event(row["events"], f"{status} (to your test inbox only)"),
                      now(), oid(sid, idx)))
    return {"status": status}


@app.put("/outreach/{sid}/{idx}/status")
def set_status(sid: str, idx: int, data: Status):
    if data.status not in STATUSES or data.status == "Draft":
        raise HTTPException(422, "Unknown status.")
    follow = data.follow_up.strip()
    if follow:
        try:
            datetime.strptime(follow, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(422, "Use a follow-up date like 2026-12-14.")
    elif data.status == "Contacted":  # sensible default: nudge after five days
        follow = (datetime.now(timezone.utc) + timedelta(days=FOLLOW_UP_DAYS)).strftime("%Y-%m-%d")
    elif data.status not in ACTIVE:
        follow = ""  # replied / closed / etc.: nothing left to chase
    with closing(db()) as conn, conn:
        row = conn.execute("SELECT events FROM outreach WHERE id=?", (oid(sid, idx),)).fetchone()
        if not row:
            raise HTTPException(404, "No message for this founder yet.")
        text = data.status + (f": {data.note}" if data.note else "") + (f" (follow up {follow})" if follow else "")
        conn.execute("UPDATE outreach SET status=?,follow_up=?,events=?,updated=? WHERE id=?",
                     (data.status, follow, log_event(row["events"], text), now(), oid(sid, idx)))
    return {"status": data.status, "follow_up": follow}


@app.get("/outreach")
def outreach():
    with closing(db()) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM outreach ORDER BY updated DESC")]
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for r in rows:
        s = BY_ID[r["startup_id"]]
        f = s["founders"][r["founder_idx"]]
        r["company"], r["founder"], r["title"] = s["company"], f["name"], f["title"]
        r["events"] = json.loads(r["events"])
        r["overdue"] = bool(r["follow_up"]) and r["follow_up"] <= today and r["status"] in ACTIVE
        r["days_since"] = (datetime.now(timezone.utc) - datetime.fromisoformat(r["updated"])).days
    rows.sort(key=lambda r: (not r["overdue"], r["updated"]), reverse=False)
    rows.sort(key=lambda r: r["overdue"], reverse=True)
    return rows


@app.post("/email-find/{sid}/{idx}")
def email_find(sid: str, idx: int, probe: bool = True):
    s = BY_ID.get(sid)
    if not s or not 0 <= idx < len(s["founders"]):
        raise HTTPException(404, "Unknown founder.")
    if not s["website"]:
        raise HTTPException(422, "No website on record, so no domain to check.")
    if SESSIONS:  # hosted: keep it under the proxy's time limit; hosts block port 25 anyway
        return emailfind.assess(s["founders"][idx]["name"], s["website"], probe=False, max_pages=5, signal_candidates=1)
    return emailfind.assess(s["founders"][idx]["name"], s["website"], probe=probe)
