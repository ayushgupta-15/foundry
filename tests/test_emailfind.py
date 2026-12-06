"""Email-finder tests: the evidence labels, with no network. Run: .venv/bin/python tests/test_emailfind.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api import emailfind, evidence  # noqa: E402

MX_OK = {"ok": True, "hosts": ["mx.example.test"], "provider": "other"}


def run(site_emails, gravatar=False, mx=MX_OK):
    emailfind.mx_info = lambda d: mx
    evidence.site_emails = lambda *a, **k: {"emails": site_emails, "pages_read": ["/"], "blocked": []}
    evidence.gravatar = lambda a: gravatar
    evidence.pgp = lambda a: False
    return emailfind.assess("Priya Nair", "https://acme.test", probe=False)


def test_published_address_is_labelled_published():
    r = run({"priya.nair@acme.test": ["/team"]})
    assert r["status"] == "published" and r["best"] == "priya.nair@acme.test"


def test_two_named_addresses_set_the_pattern_so_the_result_is_likely():
    r = run({"sam.lee@acme.test": ["/team"], "amy.cho@acme.test": ["/about"]})
    assert r["status"] == "likely" and r["best"] == "priya.nair@acme.test"


def test_role_mailboxes_do_not_set_a_pattern():
    r = run({"hello@acme.test": ["/"], "info@acme.test": ["/contact"]})
    assert r["status"] == "guess" and r["pattern_observed"] is None


def test_gravatar_makes_a_guess_likely():
    assert run({}, gravatar=True)["status"] == "likely"


def test_no_mail_servers_is_unusable():
    r = run({}, mx={"ok": False, "hosts": [], "provider": None})
    assert r["status"] == "unusable" and r["best"] is None and r["candidates"] == []


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("PASS", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(1 if fails else 0)
