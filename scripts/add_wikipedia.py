"""Add non-YC Indian startups (unicorns) from Wikipedia's openly licensed (CC BY-SA) list.

Facts taken: company, valuation + date, industry, founders (names only), website (infobox),
intro text. Nothing about founders beyond their names is invented; bios/LinkedIn stay empty.
Idempotent: removes earlier Wikipedia rows from api/startups.json before re-adding.

Run after build_db.py:  python3 scripts/add_wikipedia.py
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "api" / "startups.json"
CACHE = ROOT / ".cache"
UA = "FoundryOutreachResearch/0.1 (student assignment; polite)"
API = "https://en.wikipedia.org/w/api.php"
SRC = "Wikipedia: List of unicorn startup companies (CC BY-SA)"


def call(**params):
    params.update(format="json", formatversion=2)
    url = API + "?" + urllib.parse.urlencode(params)
    CACHE.mkdir(exist_ok=True)
    f = CACHE / ("wp_" + re.sub(r"\W+", "_", url)[-120:] + ".json")
    if f.exists():
        return json.loads(f.read_text())
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                text = r.read().decode()
            break
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(10 * (attempt + 1))  # honour the rate limit
    else:
        raise RuntimeError("Wikipedia kept rate-limiting; re-run later (cache keeps progress)")
    f.write_text(text)
    time.sleep(2)
    return json.loads(text)


def clean(s):
    s = re.sub(r"<ref[^>]*?/>|<ref.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    return re.sub(r"<[^>]+>|'''?", "", s).strip()


def parse_list():
    wt = call(action="parse", page="List_of_unicorn_startup_companies", prop="wikitext")["parse"]["wikitext"]
    rows = []
    for chunk in wt.split("\n|-"):
        if "{{flag|India}}" not in chunk:
            continue
        cells = [c.strip() for c in re.split(r"\n\|", chunk) if c.strip()]
        link = re.match(r"\[\[([^\]|]+)", cells[0]) if cells else None
        if not link or len(cells) < 6:
            continue
        rows.append({"title": link.group(1), "name": clean(cells[0]), "valuation": clean(cells[1]),
                     "date": clean(cells[2]), "industry": clean(cells[3]),
                     "founders": [clean(x) for x in re.split(r",|\band\b|;", clean(cells[5])) if clean(x)]})
    return rows


def intros(titles):
    """One title per request: batched extract queries silently truncate."""
    out = {}
    for t in titles:
        q = call(action="query", prop="extracts", exintro=1, explaintext=1, redirects=1, titles=t)["query"]
        out[t] = (q["pages"][0].get("extract", "") if q.get("pages") else "")
    return out


def website(title, name):
    """Infobox `website` field only (never citation urls), and the domain must resemble the company name."""
    wt = call(action="parse", page=title, prop="wikitext", section=0, redirects=1).get("parse", {}).get("wikitext", "")
    m = re.search(r"\|\s*website\s*=\s*(?:\{\{\s*(?:url|official website)\s*\|\s*)?\[?(?:https?://)?([\w.-]+\.[a-z]{2,}(?:\.[a-z]{2})?)", wt, re.I)
    if not m:
        return ""
    host = m.group(1).lower().removeprefix("www.")
    key = re.sub(r"[^a-z0-9]", "", name.lower())[:5]
    return f"https://{host}" if key and key in re.sub(r"[^a-z0-9]", "", host) else ""


def main():
    startups = [s for s in json.loads(OUT.read_text()) if not s["source"].startswith("Wikipedia")]
    have = {re.sub(r"\W", "", s["company"].lower()) for s in startups}
    rows = [r for r in parse_list() if re.sub(r"\W", "", r["name"].lower()) not in have]
    text = intros([r["title"] for r in rows])
    added = 0
    for r in rows:
        intro = text.get(r["title"], "")
        site = website(r["title"], r["name"])
        if "may refer to" in intro[:200] or not re.search(r"\bIndia", intro):
            print("skip (not an Indian company page):", r["name"], file=sys.stderr)
            continue
        if not (r["founders"] and site and intro):
            print("skip (incomplete):", r["name"], bool(r["founders"]), bool(site), bool(intro), file=sys.stderr)
            continue
        year = re.search(r"\d{4}", r["date"])
        first = re.split(r"(?<=[a-z0-9\)])\.\s", intro, 1)[0].rstrip(".") + "."
        startups.append({
            "id": "wp-" + re.sub(r"\W+", "-", r["name"].lower()).strip("-"),
            "company": r["name"], "one_liner": first[:220], "description": intro[:1200],
            "website": site, "yc_url": "https://en.wikipedia.org/wiki/" + r["title"].replace(" ", "_"),
            "batch": f"Unicorn {year.group() if year else ''}".strip(),
            "industry": r["industry"], "subindustry": "", "tags": [r["industry"]] if r["industry"] else [],
            "team_size": None, "hiring": False, "location": "India", "hq_country": "IN",
            "year_founded": None, "company_linkedin": "", "score": 4,
            "why_work_here": [f"valued at ${r['valuation']}B ({r['date']})" if r["valuation"] else "unicorn valuation",
                              "hiring status unknown: check their careers page"],
            "founders": [{"name": n, "title": "Co-founder", "bio": "", "linkedin": "", "twitter": ""}
                         for n in r["founders"]],
            "source": SRC,
        })
        added += 1
    startups.sort(key=lambda x: (-x["score"], x["company"].lower()))
    OUT.write_text(json.dumps(startups, indent=1, ensure_ascii=False))
    print(f"added {added} Wikipedia startups; total {len(startups)}")


if __name__ == "__main__":
    main()
