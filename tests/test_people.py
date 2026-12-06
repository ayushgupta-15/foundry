"""Person-ranking tests on tiny synthetic startups (no real people).
Run:  .venv/bin/python -m pytest tests -q     (or)     .venv/bin/python tests/test_people.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api.matching import Index  # noqa: E402
from api.people import PeopleIndex  # noqa: E402


def startup(sid, name, tags, bios, hiring=False, size=10, one="Builds software."):
    return {"id": sid, "company": name, "one_liner": one, "description": one, "website": f"https://{sid}.com",
            "yc_url": "", "batch": "W24", "industry": tags[0] if tags else "", "subindustry": "", "tags": tags,
            "team_size": size, "hiring": hiring, "location": "Bengaluru, India", "score": 3, "why_work_here": [],
            "founders": [{"name": n, "title": t, "bio": b, "linkedin": "", "twitter": ""} for n, t, b in bios],
            "source": "test"}


S = [
    startup("alpha", "Alpha", ["Fintech", "Payments"], [
        ("Ria Roy", "Founder/CEO", "Ria studied at IIT Roorkee. She built payments rails at Amazon."),
        ("Sam Lee", "Founder/CTO", "Sam is hiring engineers who want to go deep. Formerly at Google.")]),
    startup("beta", "Beta", ["Healthcare"], [("Tom Das", "Founder", "Tom graduated from IIT Delhi and runs a clinic network.")]),
    startup("gamma", "Gamma", ["Fintech"], [("Uma Rao", "Founder", "")]),
    startup("delta", "Delta", ["Analytics"], [("Vik Shah", "Founder", "Vik was a Data Scientist at a bank.")]),
]
IDX = PeopleIndex(S, Index(S))


def profile(**kw):
    base = {"name": "T", "interests": ["fintech"], "skills": [], "experience": [], "highlights": [], "education": [],
            "education_items": [], "companies": [], "answers": {}}
    base.update(kw)
    return base


def by_name(rank):
    return {r["name"]: r for r in rank}


def test_exact_school_is_reason_with_evidence_and_ranks_high():
    r = IDX.rank(profile(interests=["healthcare"], education_items=[{"institution": "IIT Roorkee", "level": "college"}]))
    ria = by_name(r)["Ria Roy"]
    assert ria["reasons"][0]["kind"] == "school" and "IIT Roorkee" in ria["reasons"][0]["text"]
    assert "IIT Roorkee" in ria["reasons"][0]["evidence"]
    assert r[0]["name"] == "Ria Roy"      # shared school beats a better topic fit elsewhere


def test_same_family_school_is_weaker_than_exact():
    r = by_name(IDX.rank(profile(education_items=[{"institution": "IIT Roorkee", "level": "college"}])))
    assert r["Tom Das"]["reasons"][0]["text"].startswith("You both studied at an IIT")
    assert r["Ria Roy"]["score"] > r["Tom Das"]["score"]


def test_shared_employer():
    r = by_name(IDX.rank(profile(companies=["Amazon"])))
    assert any(x["kind"] == "employer" and "Amazon" in x["text"] for x in r["Ria Roy"]["reasons"])


def test_multiword_interest_never_matches_through_one_word():
    r = by_name(IDX.rank(profile(interests=["data analytics"])))      # Vik's bio has "Data Scientist", not analytics
    assert not any(x["kind"] == "topic" for x in r["Vik Shah"]["reasons"])


def test_job_ad_is_not_the_hiring_industry():
    r = by_name(IDX.rank(profile(interests=["hiring"])))
    assert not any("hiring" in x["text"] and x["kind"] == "topic" for x in r["Sam Lee"]["reasons"])


def test_no_bio_still_ranked_on_company_fit_and_flagged():
    r = by_name(IDX.rank(profile()))
    assert r["Uma Rao"]["has_bio"] is False and r["Uma Rao"]["score"] > 0


def test_every_topic_reason_has_evidence():
    for p in IDX.rank(profile(interests=["fintech", "payments"], companies=["Amazon"])):
        for x in p["reasons"]:
            if x["kind"] in ("topic", "school", "employer"):
                assert x["evidence"], x


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("PASS", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(1 if fails else 0)
