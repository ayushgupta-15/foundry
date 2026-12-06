"""How sure are we that this founder is real and really at this company?

Only independent, citable sources count, and every one is a link the user can open:
  - the company's page in the YC directory, or the company's Wikipedia article (whichever the record came from)
  - the founder's own Wikipedia article
  - the company's own website naming them (found by the team-page enrichment)
A LinkedIn link is shown but NOT counted: it is supplied by the same YC page, so it is not independent, and we
never open LinkedIn ourselves (its terms forbid automated access).
The user can also confirm someone by hand after opening their LinkedIn themselves.

  confirmed  = two or more independent sources, or confirmed by the user
  listed     = one source
  unverified = none
"""


def sources(startup, founder):
    out = []
    src = startup.get("source", "")
    if src.startswith("YC"):
        out.append({"name": "YC company page", "url": startup.get("yc_url", "")})
    elif src.startswith("Wikipedia"):
        out.append({"name": "Wikipedia company article", "url": startup.get("yc_url", "")})
    if founder.get("bio_source") == "Wikipedia" and founder.get("bio_url"):
        out.append({"name": "Wikipedia article on them", "url": founder["bio_url"]})
    if founder.get("site_confirmed_url"):
        out.append({"name": "Company’s own website", "url": founder["site_confirmed_url"]})
    return [s for s in out if s["url"]]


def assess(startup, founder, manual=False):
    s = sources(startup, founder)
    level = "confirmed" if manual or len(s) >= 2 else "listed" if s else "unverified"
    return {"level": level, "sources": s, "manual": manual, "linkedin_listed": bool(founder.get("linkedin"))}
