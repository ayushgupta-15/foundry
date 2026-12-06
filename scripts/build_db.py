"""Build the Indian-startup database from public sources.

Source 1: yc-oss open dataset (https://github.com/yc-oss/api) - company facts.
Source 2: each company's public YC page (robots.txt allows /companies/<slug>) -
          founder names, titles, bios and public profile links.

Politeness: one request per 1.2 s, identifiable User-Agent, on-disk cache so a
re-run never re-fetches. Only public fields are kept; no emails are collected here.

Run:  python3 scripts/build_db.py            (uses cache in .cache/)
"""
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
OUT = ROOT / "api" / "startups.json"
UA = "FoundryOutreachResearch/0.1 (student assignment; polite 1 req/1.2s)"
DATASET = "https://yc-oss.github.io/api/companies/all.json"


def get(url, cache_name):
    CACHE.mkdir(exist_ok=True)
    path = CACHE / cache_name
    if path.exists():
        return path.read_text()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        text = r.read().decode("utf-8", "ignore")
    path.write_text(text)
    time.sleep(1.2)
    return text


def founders_from_page(slug):
    try:
        page = get(f"https://www.ycombinator.com/companies/{slug}", f"yc_{slug}.html")
    except Exception as e:  # network / 404: keep going, record nothing
        print("  skip", slug, e, file=sys.stderr)
        return None
    m = re.search(r'data-page="([^"]+)"', page)
    if not m:
        return None
    company = json.loads(html.unescape(m.group(1)))["props"]["company"]
    people = []
    for f in company.get("founders", []):
        if not f.get("full_name"):
            continue
        people.append({
            "name": f["full_name"].strip(),
            "title": (f.get("title") or "Founder").strip(),
            "bio": (f.get("founder_bio") or "").strip(),
            "linkedin": f.get("linkedin_url") or "",
            "twitter": f.get("twitter_url") or "",
        })
    return {
        "founders": people,
        "year_founded": company.get("year_founded"),
        "city": company.get("city") or "",
        "country": company.get("country") or "",
        "linkedin": company.get("linkedin_url") or "",
        "twitter": company.get("twitter_url") or "",
    }


def score(c):
    """Transparent 'would I want to work here' score. Every point is explainable."""
    s, why = 0, []
    size = c.get("team_size") or 0
    if size >= 100:
        s += 3; why.append(f"scaled to ~{size} people")
    elif size >= 20:
        s += 2; why.append(f"~{size}-person team past the seed stage")
    elif size >= 8:
        s += 1; why.append(f"~{size}-person team, early enough for ownership")
    if c.get("isHiring"):
        s += 3; why.append("currently hiring on YC's directory")
    if c.get("top_company"):
        s += 3; why.append("flagged a YC Top Company")
    if c["status"] == "Public":
        s += 2; why.append("went public")
    batch_year = int(re.search(r"\d{4}", c["batch"]).group())
    if batch_year >= 2021:
        s += 1; why.append(f"recent {c['batch']} batch")
    return s, why


def main():
    raw = json.loads(get(DATASET, "yc_all.json"))
    india = [c for c in raw if "India" in (c.get("all_locations") or "")
             and c["status"] in ("Active", "Public")]
    print(f"{len(india)} active Indian-linked YC companies")
    out = []
    for i, c in enumerate(sorted(india, key=lambda c: c["name"].lower()), 1):
        print(f"[{i}/{len(india)}] {c['name']}", file=sys.stderr)
        extra = founders_from_page(c["slug"])
        if not extra or not extra["founders"]:
            continue
        s, why = score(c)
        out.append({
            "id": c["slug"],
            "company": c["name"],
            "one_liner": c.get("one_liner") or "",
            "description": (c.get("long_description") or "").strip(),
            "website": c.get("website") or "",
            "yc_url": c["url"],
            "batch": c["batch"],
            "industry": c.get("industry") or "",
            "subindustry": (c.get("subindustry") or "").split("->")[-1].strip(),
            "tags": c.get("tags") or [],
            "team_size": c.get("team_size"),
            "hiring": bool(c.get("isHiring")),
            "location": c.get("all_locations") or "",
            "hq_country": extra["country"],
            "year_founded": extra["year_founded"],
            "company_linkedin": extra["linkedin"],
            "score": s,
            "why_work_here": why,
            "founders": extra["founders"],
            "source": "YC public directory (yc-oss dataset + company page)",
        })
    out.sort(key=lambda x: (-x["score"], x["company"].lower()))
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    n_f = sum(len(x["founders"]) for x in out)
    print(f"wrote {len(out)} startups / {n_f} founders -> {OUT}")


if __name__ == "__main__":
    main()
