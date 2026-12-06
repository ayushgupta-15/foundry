"""Regression tests for CV extraction. Synthetic CVs only (no personal data).
Run:  .venv/bin/python -m pytest tests -q     (or)     .venv/bin/python tests/test_cv.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api import cv  # noqa: E402

CLASSIC = """Aarav Mehta
aarav@example.com | +91 98765 43210 | github.com/aaravm

Education
B.Tech Computer Science, IIT Roorkee, 2027

Experience
Backend Intern at a payments startup - built UPI reconciliation APIs in Python and FastAPI

Skills
Python, FastAPI, React, PostgreSQL, Docker

Interests
fintech, hiring, AI"""

PIPE_HEADER = """Priya Nair | priya.nair@gmail.com | +91 98765 43210 | linkedin.com/in/priyanair
WORK EXPERIENCE
Razorpay — Software Engineer Intern                                  May 2025 – Aug 2025
• Built a webhook retry service in Go handling 2M events/day
Zomato, Gurugram
Product Analyst                                                      Jan 2024 – Apr 2024
• Analysed funnel drop-offs using SQL and Tableau
EDUCATION
Indian Institute of Technology Delhi — B.Tech, Electrical Engineering (CGPA 8.9)   2022 – 2026
Delhi Public School, R.K. Puram — Class XII, 96%
TECHNICAL SKILLS
Languages: Go, Python, SQL   Tools: Docker, Kubernetes, Postgres
"""

TWO_LINE_JOBS = """Kabir Rao
EXPERIENCE
Acme Robotics Pvt. Ltd. Jul 2025 – Jul 2026
Full Stack Developer Intern Remote
• Built a dashboard end to end
over 12 months using Next.js
• Shipped a CI/CD pipeline
Orbit Labs Jun 2026 – Aug 2026
Backend Intern Remote / Hybrid
• Integrated Google OAuth
PROJECTS
Atlas — Route Planner [GitHub] [Live]
Python (FastAPI), Go, PostgreSQL
• Built a planner with 12 endpoints
EDUCATION
Delhi Technological University 2023 – 2027
B.Tech, Electronics and Communication Engineering; CGPA: 8.1/10 New Delhi, India
"""

NO_HEADINGS = """Rohan Das
Final year CSE student at BITS Pilani. Interned at Swiggy (backend) and Groww (data). Built a stock screener in React and Node.js. Interested in fintech and developer tools."""

X_AT_Y = """Meera K
Experience
Backend Intern at Postman, Bengaluru (Jun 2025 - Aug 2025)
- Wrote integration tests for the collections API
Founder, Campus Cart (2024 - Present)
- Built a resale marketplace for hostel students used by 400 people
Education
B.Tech Computer Science, NIT Trichy, 2023-2027
Interests
fintech, climate"""


def test_classic():
    f = cv.extract_rules(CLASSIC)
    assert f["name"] == "Aarav Mehta" and f["email"] == "aarav@example.com"
    assert f["education_items"][0]["institution"] == "IIT Roorkee"
    assert {"Python", "FastAPI", "React"} <= set(f["skills"])
    assert {"fintech", "hiring", "AI"} <= set(f["interests"])


def test_pipe_header_and_single_line_education():
    f = cv.extract_rules(PIPE_HEADER)
    assert f["name"] == "Priya Nair"
    assert [(r["company"], r["title"]) for r in f["roles"]] == [
        ("Razorpay", "Software Engineer Intern"), ("Zomato", "Product Analyst")]
    e = f["education_items"][0]
    assert (e["institution"], e["degree"], e["field"], e["grade"]) == (
        "Indian Institute of Technology Delhi", "B.Tech", "Electrical Engineering", "8.9")
    assert f["education_items"][1]["level"] == "school"
    assert "SQL" in f["skills"] and "Docker" in f["skills"] and not any("Tools:" in s for s in f["skills"])


def test_company_then_title_on_next_line_and_wrapped_bullets():
    f = cv.extract_rules(TWO_LINE_JOBS)
    by = {r["company"]: r for r in f["roles"]}
    assert by["Acme Robotics Pvt. Ltd."]["title"] == "Full Stack Developer Intern"
    assert by["Orbit Labs"]["title"] == "Backend Intern"          # "Remote / Hybrid" stripped
    assert len(by["Acme Robotics Pvt. Ltd."]["bullets"]) == 2     # wrapped line merged, not a 3rd bullet
    assert f["roles"][0]["company"] == "Orbit Labs"                # newest first
    assert f["projects"][0]["name"] == "Atlas" and "Go" in f["projects"][0]["tech"]
    assert f["education_items"][0]["field"] == "Electronics and Communication Engineering"


def test_no_headings_falls_back_and_warns():
    f = cv.extract_rules(NO_HEADINGS)
    assert {"Swiggy", "Groww"} <= set(f["companies"])
    assert f["education_items"][0]["institution"] == "BITS Pilani"
    assert {"React", "Node.js"} <= set(f["skills"])
    assert any("No clear sections" in w for w in f["warnings"])


def test_title_at_company_and_founder_styles():
    f = cv.extract_rules(X_AT_Y)
    assert {(r["company"], r["title"]) for r in f["roles"]} == {("Postman", "Backend Intern"), ("Campus Cart", "Founder")}
    assert f["education_items"][0]["institution"] == "NIT Trichy"


def test_every_inferred_interest_has_evidence():
    f = cv.extract_rules(TWO_LINE_JOBS)
    assert all(i["evidence"] for i in f["interests_items"])


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("PASS", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(1 if fails else 0)
