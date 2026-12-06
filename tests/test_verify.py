"""Verification tests. Run: .venv/bin/python tests/test_verify.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api import verify  # noqa: E402

YC = {"source": "YC public directory", "yc_url": "https://www.ycombinator.com/companies/zed"}
WIKI = {"source": "Wikipedia: List", "yc_url": "https://en.wikipedia.org/wiki/Zed"}


def test_levels():
    assert verify.assess(YC, {"name": "A"})["level"] == "listed"
    assert verify.assess(YC, {"name": "A", "site_confirmed_url": "https://zed.com/team"})["level"] == "confirmed"
    assert verify.assess(WIKI, {"name": "A", "bio_source": "Wikipedia", "bio_url": "https://en.wikipedia.org/wiki/A"})["level"] == "confirmed"
    assert verify.assess({"source": "x"}, {"name": "A"})["level"] == "unverified"


def test_manual_confirmation_counts_but_linkedin_alone_does_not():
    assert verify.assess(YC, {"name": "A", "linkedin": "https://linkedin.com/in/a"})["level"] == "listed"
    assert verify.assess(YC, {"name": "A"}, manual=True)["level"] == "confirmed"


def test_every_source_has_a_link():
    a = verify.assess(YC, {"name": "A", "site_confirmed_url": "https://zed.com"})
    assert all(s["url"].startswith("http") for s in a["sources"])


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)
