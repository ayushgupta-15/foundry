"""Give founders of Wikipedia-sourced companies a bio, from their own Wikipedia article (CC BY-SA).

Safety: a founder's article is accepted ONLY if its intro mentions the founder's company, or describes an
Indian entrepreneur/executive (so "Amit Gupta" can't resolve to an unrelated person with the same name), and
is not a disambiguation page.
Each bio carries bio_source / bio_url so the UI attributes it and tells the reader to verify it.

Run after add_wikipedia.py:  python3 scripts/add_wikipedia_people.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import add_wikipedia as wp  # noqa: E402

OUT = wp.OUT


def intro(title):
    q = wp.call(action="query", prop="extracts", exintro=1, explaintext=1, redirects=1, titles=title)["query"]
    page = q["pages"][0] if q.get("pages") else {}
    return page.get("title", title), ("" if page.get("missing") else page.get("extract", ""))


def main():
    startups = json.loads(OUT.read_text())
    ok = skipped = 0
    for s in startups:
        if not s["source"].startswith("Wikipedia"):
            continue
        key = re.sub(r"[^a-z0-9]", "", s["company"].lower())[:5]
        for f in s["founders"]:
            if f.get("bio_source") == "Wikipedia":  # idempotent: re-evaluate earlier Wikipedia bios
                for k in ("bio", "bio_source", "bio_url"):
                    f.pop(k, None)
                f["bio"] = ""
            if f.get("bio"):
                continue
            title, text = intro(f["name"])
            flat = re.sub(r"[^a-z0-9]", "", text.lower())
            indian_founder = re.search(r"\bIndia", text) and re.search(
                r"entrepreneur|founder|businessman|executive|\bCEO\b|co-founder", text, re.I)
            parts = [re.sub(r"[^a-z]", "", w.lower()) for w in f["name"].split()]
            starts_with_name = all(p in re.sub(r"[^a-z ]", "", text[:120].lower()).replace(" ", "") for p in parts if p)
            if not text or "may refer to" in text[:200] or not starts_with_name or not (key in flat or indian_founder):
                print(f"skip {f['name']} ({s['company']}): no matching article", file=sys.stderr)
                skipped += 1
                continue
            first = re.split(r"(?<=[a-z0-9\)])\.\s+(?=[A-Z])", re.sub(r"\s+", " ", text).strip())[0]
            f["bio"] = first if first.endswith(".") else first + "."  # first sentence only: identity, not unverified detail
            f["bio_source"] = "Wikipedia"
            f["bio_url"] = "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")
            ok += 1
    OUT.write_text(json.dumps(startups, indent=1, ensure_ascii=False))
    print(f"added {ok} Wikipedia founder bios, skipped {skipped}")


if __name__ == "__main__":
    main()
