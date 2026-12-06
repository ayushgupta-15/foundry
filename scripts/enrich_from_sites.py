"""Fill thin or missing founder bios from each company's OWN public team/about pages.

Polite by construction: robots.txt honoured, 1 request/second/host, cached, <= 8 pages per company, identifiable
User-Agent. We keep only the text a company publishes about its own founder, link the page it came from, and
never overwrite a bio that already exists (a thin one is *extended* in `bio_more`).
Also records `site_confirmed_url`: a page on the company's own site that names the founder.

Run:  .venv/bin/python scripts/enrich_from_sites.py [--limit N]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from api import evidence, siteparse  # noqa: E402

OUT = ROOT / "api" / "startups.json"
THIN = 100


def main():
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 10**6
    startups = json.loads(OUT.read_text())
    stats = {"companies": 0, "filled": 0, "extended": 0, "confirmed": 0, "pages": 0}
    for s in startups:
        if stats["companies"] >= limit:
            break
        targets = [f for f in s["founders"] if len(f.get("bio", "")) < THIN or not f.get("site_confirmed_url")]
        if not targets or not s["website"]:
            continue
        stats["companies"] += 1
        print(f"== {s['company']} ({len(targets)} founders)", file=sys.stderr)
        parsed = []
        for url, html in evidence.crawl_team_pages(s["website"]):
            stats["pages"] += 1
            blocks, ld = siteparse.parse(html)
            parsed.append((url, blocks, ld))
        for f in targets:
            best = None
            for url, blocks, ld in parsed:
                r = siteparse.find_person(blocks, ld, f["name"])
                if r["confirmed"] and not f.get("site_confirmed_url"):
                    f["site_confirmed_url"] = url
                    stats["confirmed"] += 1
                if r["bio"] and (best is None or len(r["bio"]) > len(best[0])):
                    best = (r["bio"], url, r["how"])
            if not best:
                continue
            bio, url, how = best
            if not f.get("bio"):
                f["bio"], f["bio_source"], f["bio_url"] = bio, "Company website", url
                stats["filled"] += 1
            elif len(f["bio"]) < THIN and bio[:60] not in f["bio"]:
                f["bio_more"], f["bio_more_url"] = bio, url
                stats["extended"] += 1
    OUT.write_text(json.dumps(startups, indent=1, ensure_ascii=False))
    print(stats)


if __name__ == "__main__":
    main()
