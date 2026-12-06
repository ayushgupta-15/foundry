"""Team-page parsing tests on synthetic HTML. Run: .venv/bin/python tests/test_siteparse.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api import siteparse  # noqa: E402


def find(html, name):
    blocks, ld = siteparse.parse(html)
    return siteparse.find_person(blocks, ld, name)


HEADING = """<html><body><nav>Home Team About</nav><div class="team">
<div><h3>Priya Sharma</h3><p>Co-founder &amp; CEO</p><p>Priya spent six years at Google building payments infrastructure before starting Acme. She studied at IIT Delhi.</p></div>
<div><h3>Rahul Mehta</h3><p>CTO</p><p>Rahul previously led engineering at Razorpay and holds a degree from BITS Pilani.</p></div>
</div><footer>© 2026 Acme. All rights reserved.</footer></body></html>"""


def test_heading_then_paragraph_picks_the_right_person():
    a, b = find(HEADING, "Priya Sharma"), find(HEADING, "Rahul Mehta")
    assert a["confirmed"] and "Google" in a["bio"] and "Razorpay" not in a["bio"]
    assert b["confirmed"] and "Razorpay" in b["bio"] and "Google" not in b["bio"]


def test_role_line_is_not_taken_as_bio():
    assert find(HEADING, "Priya Sharma")["bio"].startswith("Priya spent")


def test_jsonld_person_description():
    html = '<script type="application/ld+json">{"@type":"Person","name":"Dev Rao","description":"Dev Rao is a former Microsoft engineer who founded Zed in 2021."}</script>'
    r = find(html, "Dev Rao")
    assert r["confirmed"] and "Microsoft" in r["bio"] and r["how"] == "schema.org Person"


def test_paragraph_about_them():
    r = find("<p>Meera Iyer is the founder of Orbit. Before that she worked at Swiggy for five years leading growth.</p>", "Meera Iyer")
    assert "Swiggy" in r["bio"]


def test_company_marketing_copy_is_never_a_person_bio():
    r = find("<h3>Sam Lee</h3><p>We are building the future of payments for everyone across the country today.</p>", "Sam Lee")
    assert r["confirmed"] and r["bio"] == ""


def test_name_on_page_without_bio_is_confirmed_but_empty():
    r = find("<ul><li>Tara Nair</li></ul>", "Tara Nair")
    assert r["confirmed"] and r["bio"] == ""


def test_absent_person_not_confirmed():
    assert not find(HEADING, "Zoya Khan")["confirmed"]


def test_does_not_run_into_next_persons_block():
    html = "<h3>Ann Bell</h3><h3>Bob Cole</h3><p>Bob Cole built a logistics network that now serves forty cities across India.</p>"
    r = find(html, "Ann Bell")
    assert r["confirmed"] and r["bio"] == ""


def test_boilerplate_never_becomes_bio():
    r = find("<h3>Kim Ray</h3><p>We use cookies to improve your experience. Accept all cookies to continue browsing this site.</p>", "Kim Ray")
    assert r["bio"] == ""


def test_product_copy_next_to_a_name_is_not_their_bio():
    html = "<h3>Vishu Bansal</h3><p>Four steps: you learn a tech stack, build skills through projects, then access hiring drives.</p>"
    r = find(html, "Vishu Bansal")
    assert r["confirmed"] and r["bio"] == ""


def test_short_real_bio_is_kept():
    r = find("<h3>Priyanshu Agarwal</h3><p>IIT Delhi graduate. Oversees operations, online learning and student support.</p>", "Priyanshu Agarwal")
    assert "IIT Delhi" in r["bio"]


def test_description_of_the_page_is_not_a_bio():
    html = "<h3>Rahul Varma</h3><p>The founder profile covers Unschool's courses, internship model and investor backing.</p>"
    assert find(html, "Rahul Varma")["bio"] == ""


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("PASS", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(1 if fails else 0)
