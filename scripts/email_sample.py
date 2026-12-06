"""Run the founder-email pipeline on a real sample and write the results.

Reads api/startups.json, picks a diverse sample (hiring YC companies + Wikipedia unicorns), and for each
founder: domain -> MX -> the company's own published addresses -> pattern inference -> ranked candidates
-> Gravatar confirmation. Never sends mail. SMTP probing is attempted only if port 25 is open.

Run:  .venv/bin/python scripts/email_sample.py [n_companies]
Out:  data/email_sample.json  and  data/email_sample.md
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from api import emailfind  # noqa: E402


def pick(startups, n):
    yc = [s for s in startups if s["hiring"] and not s["source"].startswith("Wikipedia")][: n - 5]
    wp = [s for s in startups if s["source"].startswith("Wikipedia")][:5]
    return yc + wp


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    startups = json.loads((ROOT / "api" / "startups.json").read_text())
    rows = []
    for s in pick(startups, n):
        print(f"== {s['company']}", file=sys.stderr)
        for f in s["founders"][:2]:
            r = emailfind.assess(f["name"], s["website"])
            rows.append({"founder": f["name"], "company": s["company"], "domain": r["domain"],
                         "mail_provider": r["mx"]["provider"], **{k: r[k] for k in (
                             "status", "best", "why", "pattern_observed", "company_published", "pages_read",
                             "robots_blocked", "named_published", "company_shape")},
                         "candidates": [{"email": c["email"], "prior": c["prior"], "gravatar": c.get("gravatar"),
                                         "pgp": c.get("pgp")} for c in r["candidates"][:4]]})
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "email_sample.json").write_text(json.dumps(rows, indent=1))
    lines = ["| Founder | Company | Best candidate | Status | Evidence |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['founder']} | {r['company']} | `{r['best']}` | {r['status']} | {r['why']} |")
    (ROOT / "data" / "email_sample.md").write_text("\n".join(lines) + "\n")
    from collections import Counter
    print(Counter(r["status"] for r in rows), f"founders: {len(rows)}")


if __name__ == "__main__":
    main()
