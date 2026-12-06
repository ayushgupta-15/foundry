"""Explainable ranking: IDF-weighted overlap between a candidate profile and each startup.

No model, no API. Every point of score maps to a (term, where-it-was-found) pair, and
those pairs are returned as the human-readable "why this person" reasons.
"""
import math
import re
from collections import Counter

STOP = set("""a an and are as at be by for from has have in into is it its of on or our that the their this to
we with you your will can more most all any using use built build builds building help helps company platform
india indian based new one than who which also over per via such other while across within
startup startups deployed deploy deployment application applications service services system systems end full-stack
stack project projects feature features user users product products tool tools work working worked built
production real live now time team teams make makes making around like get gets get large small
first second third best great good better top leading largest career careers people world future impact
solution solutions""".split())

# Light synonym folding so "ML" in a CV meets "machine learning" in a pitch.
SYN = {
    "ml": "machine learning", "ai": "artificial intelligence", "llm": "language model", "llms": "language model",
    "nlp": "natural language", "devops": "infrastructure", "saas": "software service", "b2b": "business",
    "fintech": "financial technology", "edtech": "education", "healthtech": "healthcare", "api": "apis",
    "js": "javascript", "ts": "typescript", "py": "python", "k8s": "kubernetes", "genai": "generative",
    "upi": "payments", "ecommerce": "commerce", "e-commerce": "commerce", "cv": "computer vision",
}

# Where a matched term was found -> how much it counts and how we phrase it.
FIELD_WEIGHT = {"tag": 3.0, "one_liner": 2.0, "description": 1.0, "bio": 1.5}
PROFILE_WEIGHT = {"interests": 3.5, "answers": 3.0, "skills": 0.9, "experience": 1.0, "education": 0.5}
STAGE_RANGE = {"early": (0, 30), "growth": (31, 300), "scaled": (301, 10**7)}


def _norm(w):
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


def flat_tokens(text):
    """Ordered normalised words. A synonym expansion ("llm" -> "language model") stays ONE unit."""
    flat = []
    for w in re.findall(r"[a-z][a-z+#.\-]{1,}", text.lower()):
        w = w.strip(".-")
        if w in SYN:
            flat.append(SYN[w])
        elif w not in STOP and len(w) > 1:
            flat.append(_norm(w))
    return flat


def tokens(text):
    """Unigrams + bigrams."""
    flat = flat_tokens(text)
    grams = set(flat)
    for a, b in zip(flat, flat[1:]):
        grams.add(f"{a} {b}")
    return grams


def item_tokens(item):
    """Tokens for ONE interest/skill. A multi-word item matches only as a phrase: 'data' alone is not
    'data analytics', and 'developer' alone is not 'developer tools'."""
    flat = flat_tokens(item)
    if len(flat) <= 1:
        return set(flat)
    return {f for f in flat if " " in f} | {f"{a} {b}" for a, b in zip(flat, flat[1:])}


DOMAIN_VOCAB = set()


def domain_vocab():
    """Terms that can plausibly be a *shared interest*: skills and domains (not 'scaled', 'module' or 'data')."""
    if not DOMAIN_VOCAB:
        from . import cv
        entries = [s.replace("-", " ") for s in cv.SKILL_VOCAB] + list(cv.INTEREST_LEXICON) + [
            "fintech", "financial technology", "healthcare", "education", "gaming", "recruiting", "payments",
            "logistics", "climate", "agriculture", "insurance", "lending", "robotics", "security", "analytics",
            "marketplace", "saas", "devtools"]
        for e in entries:
            DOMAIN_VOCAB.update(item_tokens(e))  # multi-word entries match as phrases only
        DOMAIN_VOCAB.difference_update({"go", "c", "r"})  # English words; "Go" the language needs context
    return DOMAIN_VOCAB


def full_bio(f):
    """Public bio text for a founder: their YC profile, extended by their company's own team page when thin."""
    return " ".join(x for x in (f.get("bio", ""), f.get("bio_more", "")) if x)


def startup_fields(s):
    founder_bio = " ".join(full_bio(f) for f in s["founders"])
    return {
        "tag": tokens(" ".join(s["tags"] + [s["industry"], s["subindustry"]])),
        "one_liner": tokens(s["one_liner"]),
        "description": tokens(s["description"]),
        "bio": tokens(founder_bio),
    }


def profile_tokens(profile):
    """Token sets per profile source, plus a map back to the candidate's own wording for display."""
    ans = profile.get("answers") or {}
    sources = {
        "interests": profile.get("interests", []), "skills": profile.get("skills", []),
        "experience": profile.get("experience", []) + profile.get("highlights", []),
        "education": profile.get("education", []), "answers": [ans.get("goal", "")],
    }
    ptoks = {k: tokens(" ".join(v)) for k, v in sources.items()}
    disp = {}
    for k in ("interests", "skills"):
        ptoks[k] = set().union(*(item_tokens(i) for i in sources[k])) if sources[k] else set()
        for item in sources[k]:
            for tok in item_tokens(item):
                disp.setdefault(tok, item)
    return ptoks, disp


class Index:
    def __init__(self, startups):
        self.startups = startups
        self.fields = {s["id"]: startup_fields(s) for s in startups}
        df = Counter()
        for f in self.fields.values():
            df.update(set().union(*f.values()))
        n = len(startups)
        self.idf = {t: math.log((n + 1) / (c + 0.5)) for t, c in df.items()}

    def rank(self, profile, limit=None, prefer_hiring=True):
        """profile: {skills:[], interests:[], experience:[], education:[]} -> ranked startups."""
        ans = profile.get("answers") or {}
        ptoks, disp = profile_tokens(profile)
        out = []
        for s in self.startups:
            f = self.fields[s["id"]]
            score, hits = 0.0, {}
            for pk, pset in ptoks.items():
                for fk, fset in f.items():
                    for t in pset & fset:
                        idf = self.idf.get(t, 0)
                        if idf < 0.8:  # ubiquitous words carry no signal
                            continue
                        if pk in ("experience", "answers", "education") and " " not in t and t not in domain_vocab():
                            continue  # "assistant", "module": words from your achievements are not shared interests
                        gain = idf * PROFILE_WEIGHT[pk] * FIELD_WEIGHT[fk] * (1.6 if " " in t else 1.0)
                        key = t
                        if key not in hits or gain > hits[key]["gain"]:
                            hits[key] = {"term": t, "profile": pk, "found_in": fk, "gain": gain}
            # Terms that are substrings of a longer hit are redundant ("learning" vs "machine learning").
            kept = []
            for h in sorted(hits.values(), key=lambda h: (-len(h["term"].split()), -h["gain"])):
                if not any(h["term"] in k["term"] for k in kept):
                    kept.append(h)
            kept.sort(key=lambda h: -h["gain"])
            score = sum(h["gain"] for h in kept)
            prior = 0.15 * s["score"] + (1.5 if prefer_hiring and s["hiring"] else 0)
            extra = []
            lo_hi = STAGE_RANGE.get(ans.get("stage"))
            if lo_hi and s.get("team_size") is not None and lo_hi[0] <= s["team_size"] <= lo_hi[1]:
                prior += 0.7
                extra.append(f"{s['company']} has about {s['team_size']} people, the {ans['stage']} stage you asked for.")
            wants = [c.strip().lower() for c in re.split(r"[,/]", ans.get("location", "")) if c.strip()]
            place = next((w for w in wants if w in (s.get("location") or "").lower()), None)
            if place:
                prior += 0.7
                extra.append(f"{s['company']} is based in {place.title()}, where you want to work.")
            out.append({
                "id": s["id"],
                "match_score": round(score + prior, 2),
                "fit_score": round(score, 2),
                "reasons": [reason(h, s, disp) for h in kept[:3]] + extra,
                "shared_terms": [h["term"] for h in kept[:6]],
            })
        out.sort(key=lambda r: -r["match_score"])
        top = out[0]["match_score"] or 1
        for r in out:
            r["match_pct"] = round(100 * r["match_score"] / top)
        return out[:limit] if limit else out


PROFILE_PHRASE = {
    "interests": "You’re interested in {t}", "skills": "You know {t}",
    "experience": "Your experience mentions {t}", "education": "Your education mentions {t}",
    "answers": "You said you want {t}",
}
FIELD_PHRASE = {
    "tag": "{c} is tagged {t}", "one_liner": "{c} describes itself around {t}",
    "description": "{c} works on {t}", "bio": "a founder’s bio mentions {t}",
}


def reason(h, s, disp=None):
    term = (disp or {}).get(h["term"], h["term"]) if h["profile"] != "answers" else h["term"]
    return (PROFILE_PHRASE[h["profile"]].format(t=term) + " — "
            + FIELD_PHRASE[h["found_in"]].format(c=s["company"], t=term) + ".")
