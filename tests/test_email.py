"""Email generation tests (synthetic). Run: .venv/bin/python tests/test_email.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api import emailgen  # noqa: E402

PROFILE = {"name": "Asha Rao", "roles": [{"company": "Acme Pay", "title": "Backend Intern", "end": "Aug 2025",
           "bullets": ["Built UPI reconciliation APIs in Python"]}], "projects": [], "answers": {"looking_for": ["Internship"]}}
S = {"company": "Zed", "one_liner": "Payments for India", "description": "", "tags": [], "hiring": True}
F = {"name": "Dev Rao", "title": "CEO", "bio": "Dev studied at IIT Roorkee and loves fintech."}


def person(*reasons):
    return {"reasons": list(reasons)}


SCHOOL = {"kind": "school", "text": "x", "evidence": "Dev studied at IIT Roorkee", "data": {"mine": "IIT Roorkee", "theirs": "IIT Roorkee", "exact": True}}
TOPIC = {"kind": "topic", "text": "x", "evidence": "loves fintech", "data": {"term": "fintech", "pk": "interests"}}
EMP = {"kind": "employer", "text": "x", "evidence": "", "data": {"name": "Acme Pay"}}


def test_school_beats_topic_in_opening():
    d = emailgen.deterministic(PROFILE, S, F, person(TOPIC, SCHOOL))
    assert "IIT Roorkee" in d["body"].split("\n\n")[1] and d["hook"]["kind"] == "school"


def test_priority_school_employer_topic():
    assert emailgen.pick_hook(person(TOPIC, EMP, SCHOOL))["kind"] == "school"
    assert emailgen.pick_hook(person(TOPIC, EMP))["kind"] == "employer"
    assert emailgen.pick_hook(person())  is None


def test_no_hook_falls_back_to_company_and_says_so():
    d = emailgen.deterministic(PROFILE, S, F, person())
    assert d["hook"]["kind"] == "company" and "Zed" in d["body"]


def test_ask_uses_stated_goal_and_hiring():
    assert "internship" in emailgen.ask(PROFILE, S)


def test_generated_draft_passes_own_fact_check():
    for p in (person(SCHOOL), person(TOPIC), person(EMP), person()):
        d = emailgen.deterministic(PROFILE, S, F, p)
        assert emailgen.fact_check(d["body"], PROFILE, S, F) == [], d["body"]


def test_fact_check_flags_invented_company_and_number():
    flags = [f["text"] for f in emailgen.fact_check("I worked at Google and grew revenue 300%.", PROFILE, S, F)]
    assert "Google" in flags and any("300" in f for f in flags)


def test_oneliner_never_truncated_midphrase():
    out = emailgen.clean_oneliner("acorns for India. Every time you swipe you make a digital…")
    assert out == "acorns for India" and "…" not in out


def test_verb_lowercase_only_for_verbs():
    assert emailgen._verb_first("Built JobForge AI") == "built JobForge AI"
    assert emailgen._verb_first("JobForge AI is great") == "JobForge AI is great"


def test_lists_are_not_cut_and_abbreviations_not_flagged():
    assert emailgen._clause("Automated build, test, and deploy pipelines for services") .endswith("services")
    assert emailgen.fact_check("Thanks. P.S. Zed looks great.", PROFILE, S, F) == []
    assert [f["text"] for f in emailgen.fact_check("I worked at Stripe.", PROFILE, S, F)] == ["Stripe"]


def test_no_repeated_company_names():
    s = {**S, "one_liner": "Zed is the payments layer for India"}
    b = emailgen.deterministic(PROFILE, s, F, person())["body"]
    assert "Zed (Zed" not in b and b.count("Acme Pay") == 1


def test_numbers_must_match_whole_figures():
    profile = {"name": "A", "roles": [{"company": "Acme", "start": "Jun 2019", "bullets": ["Cut latency by 40%", "Served 2,000 users"]}]}
    flagged = lambda t: [f["text"] for f in emailgen.fact_check(t, profile, S, F)]
    assert flagged("We raised $9M") == ["$9M"]          # a lone 9 inside 2019 must not back it
    assert flagged("I cut latency by 40%") == []
    assert flagged("I cut it by 4%") == ["4%"]
    assert flagged("Served 2,000 users") == []


def test_the_template_does_not_flag_itself():
    p = {"name": "Asha", "roles": [], "projects": [], "answers": {}}
    d = emailgen.deterministic(p, S, F, {"reasons": []})
    assert emailgen.fact_check(d["subject"] + "\n" + d["body"], p, S, F) == []
    s2 = dict(S, company="100x")                         # a company name that starts with digits
    d = emailgen.deterministic(p, s2, F, {"reasons": []})
    assert emailgen.fact_check(d["subject"] + "\n" + d["body"], p, s2, F) == []


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("PASS", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(1 if fails else 0)
