"""Background extraction tests on synthetic bios (no real people).
Run:  .venv/bin/python tests/test_background.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api import background  # noqa: E402

START = {"company": "Alpha", "yc_url": "https://example.com/alpha"}
NAMES = ["Amazon", "Google", "Paytm"]


def bg(bio, **kw):
    return background.build({"name": "Ria Roy", "bio": bio, **kw}, START, NAMES)


def test_extracts_school_employer_venture_years_with_evidence():
    b = bg("Ria studied at IIT Roorkee. She worked at Amazon for 8 years. She co-founded Zed Labs in 2019.")
    assert [s["name"] for s in b["schools"]] == ["IIT Roorkee"] and "IIT Roorkee" in b["schools"][0]["evidence"]
    assert [e["name"] for e in b["employers"]] == ["Amazon"]
    assert [v["name"] for v in b["ventures"]] == ["Zed Labs"]
    assert b["years"]["n"] == 8


def test_no_bio_returns_empty_not_guesses():
    b = bg("")
    assert not b["has_bio"] and not b["schools"] and not b["employers"] and not b["sections"]


def test_junk_names_are_rejected():
    b = bg("She was head of growth at Paytm, India's largest platform. Previously she worked in Data Engineering at Infrastructure.")
    assert [e["name"] for e in b["employers"]] == ["Paytm"]
    assert not b["ventures"]


def test_current_company_is_not_a_past_employer():
    b = bg("Ria is the founder of Alpha. Previously at Google.")
    assert [e["name"] for e in b["employers"]] == ["Google"]


def test_launched_is_career_not_founder_journey():
    b = bg("Launched an Amazon billing module used by developers.")
    assert "Founder journey" not in b["sections"]


def test_every_sentence_is_kept_verbatim_in_a_section():
    bio = "Ria studied at IIT Roorkee. She loves chess."
    b = bg(bio)
    assert " ".join(s for v in b["sections"].values() for s in v).count("chess") == 1


def test_source_is_attributed():
    b = bg("Ria is a founder.", bio_source="Wikipedia", bio_url="https://en.wikipedia.org/wiki/Ria")
    assert b["source"] == "Wikipedia" and b["source_url"].endswith("/Ria")


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("PASS", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(1 if fails else 0)
