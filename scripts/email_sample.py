"""Run the founder-email pipeline on a real sample and write the results.

Reads api/startups.json, picks a diverse sample (hiring YC companies + Wikipedia unicorns), and for each
founder: domain -> MX -> the company's own published addresses -> pattern inference -> ranked candidates
-> Gravatar confirmation. Never sends mail. SMTP probing is attempted only if port 25 is open.

Run:  .venv/bin/python scripts/email_sample.py [n_companies]
Out:  data/email_sample.json  and  data/email_sample.md
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from api import emailfind, evidence  # noqa: E402


def pick(startups, n):
    yc = [s for s in startups if s["hiring"] and not s["source"].startswith("Wikipedia")][: n - 5]
    wp = [s for s in startups if s["source"].startswith("Wikipedia")][:5]
    return yc + wp


def parts(name):
    p = [re.sub(r"[^a-z]", "", x.lower()) for x in name.split()]
    p = [x for x in p if x]
    return (p[0], p[-1]) if len(p) > 1 else (p[0] if p else "", "")


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    startups = json.loads((ROOT / "api" / "startups.json").read_text())
    rows = []
    for s in pick(startups, n):
        domain = emailfind.domain_of(s["website"])
        print(f"== {s['company']} ({domain})", file=sys.stderr)
        mx = emailfind.mx_info(domain)
        ev = evidence.site_emails(s["website"], domain) if mx["ok"] else {"emails": {}, "pages_read": [], "blocked": []}
        named = {a: p for a, p in ev["emails"].items() if evidence.classify(a) == "named"}
        company_shape = evidence.dominant_shape(named)
        generic = [a for a in ev["emails"] if evidence.classify(a) == "generic"]
        for f in s["founders"][:2]:
            first, last = parts(f["name"])
            observed = next((evidence.infer_pattern(a, first, last) for a in named
                             if evidence.infer_pattern(a, first, last)), None) or company_shape
            cands = emailfind.candidates(f["name"], domain, observed) if mx["ok"] else []
            for c in cands[:3]:
                c["gravatar"] = evidence.gravatar(c["email"])
                c["pgp"] = evidence.pgp(c["email"])
            direct = next((a for a in named if first and a.split("@")[0].startswith(first)), None)
            top = cands[0] if cands else None
            if direct:
                status, why = "published", f"Address published on {ev['emails'][direct][0]} of the company site"
            elif any(c.get("pgp") for c in cands[:3]):
                top = next(c for c in cands[:3] if c["pgp"])
                status, why = "confirmed", "Owner-verified PGP key published for this exact address"
            elif any(c["gravatar"] for c in cands[:3]):
                top = next(c for c in cands[:3] if c["gravatar"])
                status, why = "likely", "A public Gravatar exists for this exact address"
            elif observed:
                status, why = "likely", f"Company's own named addresses follow {observed}"
            elif mx["ok"]:
                status, why = "guess", "Only the domain's mail setup and global pattern priors support this"
            else:
                status, why = "unusable", "Domain has no mail servers"
            rows.append({
                "founder": f["name"], "company": s["company"], "domain": domain,
                "mail_provider": mx["provider"], "status": status, "best": direct or (top["email"] if top else None),
                "why": why, "pattern_observed": observed, "company_published": generic[:3] + list(named)[:3],
                "pages_read": ev["pages_read"], "robots_blocked": ev["blocked"],
                "named_published": list(named), "company_shape": company_shape,
                "candidates": [{"email": c["email"], "prior": c["prior"], "gravatar": c.get("gravatar"), "pgp": c.get("pgp")} for c in cands[:4]],
            })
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
