"""Rank *people* (founders), not just companies.

A person's score = how well their company fits you  +  what you personally share with them.
What you share is read from their own public bio:
    same school        strongest signal (a real reason to reply)
    same past employer next
    topics in their bio that match your interests / goal / skills
    role fit           small nudge (e.g. a CTO for an engineering profile)
Every reason carries evidence: the sentence of the bio it came from. Founders without a bio
(e.g. Wikipedia-sourced) are ranked on company fit alone, and the UI says so.
"""
import math
import re
from collections import Counter

from . import cv
from .matching import PROFILE_WEIGHT, SYN, Index, domain_vocab, full_bio, profile_tokens, tokens

SCHOOLS = [  # (regex, canonical form). First match per regex only.
    (r"\b(?:IIT|Indian Institute of Technology)\b[\s,.-]*(Delhi|Bombay|Madras|Kanpur|Kharagpur|Roorkee|Guwahati|Hyderabad|BHU|Indore|Mandi|Ropar|Jodhpur|Patna|Gandhinagar|Dhanbad|ISM)?", "iit"),
    (r"\b(?:NIT|National Institute of Technology)\b[\s,.-]*(Trichy|Tiruchirappalli|Warangal|Surathkal|Calicut|Allahabad|Kurukshetra|Jaipur|Rourkela|Durgapur|Nagpur|Bhopal|Silchar|Srinagar)?", "nit"),
    (r"\bBITS\b(?:[\s,.-]*(Pilani|Goa|Hyderabad))?", "bits"),
    (r"\b(?:IIIT|International Institute of Information Technology)\b[\s,.-]*(Hyderabad|Delhi|Bangalore|Allahabad)?", "iiit"),
    (r"\b(?:IIM|Indian Institute of Management)\b[\s,.-]*(Ahmedabad|Bangalore|Calcutta|Lucknow|Indore|Kozhikode)?", "iim"),
    (r"\b(?:Delhi Technological University|DTU|Delhi College of Engineering)\b", "dtu"),
    (r"\b(?:NSIT|NSUT|Netaji Subhas (?:Institute|University) of Technology)\b", "nsut"),
    (r"\b(?:Stanford)\b", "stanford"), (r"\bMIT\b|Massachusetts Institute of Technology", "mit"),
    (r"\bHarvard\b", "harvard"), (r"\b(?:UC )?Berkeley\b", "berkeley"),
    (r"\bCarnegie Mellon\b|\bCMU\b", "cmu"), (r"\bCornell\b", "cornell"), (r"\bColumbia\b", "columbia"),
    (r"\bWharton\b", "wharton"), (r"\bOxford\b", "oxford"), (r"\bCambridge\b", "cambridge"),
    (r"\bPrinceton\b", "princeton"), (r"\bYale\b", "yale"), (r"\bGeorgia Tech\b", "georgia tech"),
    (r"\bISB\b|Indian School of Business", "isb"), (r"\bSRCC\b", "srcc"), (r"\bBITS\b", "bits"),
]
TITLE_NICE = {"Founder/CEO": "Founder & CEO", "Founder/CTO": "Founder & CTO", "Founder/COO": "Founder & COO",
              "Founder/Director": "Founder & Director"}
ENGINEERING = {"python", "javascript", "typescript", "react", "next.js", "node.js", "go", "fastapi", "sql", "docker",
               "postgresql", "java", "c++", "kubernetes", "aws", "react.js", "mongodb", "redis"}


def schools_in(text):
    """[(canonical, display, sentence)] for every school mentioned in `text`."""
    out, seen = [], set()
    for rx, base in SCHOOLS:
        for m in re.finditer(rx, text or ""):
            suffix = (m.group(1) if m.lastindex else "") or ""
            canon = f"{base} {suffix.lower()}".strip()
            if canon in seen or (base == "bits" and canon == "bits" and "bits pilani" in seen):
                continue
            seen.add(canon)
            shown = (f"{base.upper()} {suffix.title()}".strip() if base in ("iit", "nit", "iiit", "iim") else
                     f"BITS {suffix.title()}".strip() if base == "bits" else m.group(0).strip(" ,.-"))
            out.append((canon, shown, sentence_around(text, m.start())))
    return out


def sentence_around(text, pos, limit=190):
    """The sentence containing `pos`, trimmed to a window centred on the match so the evidence is visible."""
    start = max(text.rfind(".", 0, pos) + 1, text.rfind("\n", 0, pos) + 1)
    end_dot = text.find(".", pos)
    end = len(text) if end_dot < 0 else end_dot + 1
    raw, off = text[start:end], pos - start
    lead = len(raw) - len(raw.lstrip())
    if len(re.sub(r"\s+", " ", raw).strip()) > limit:
        lo, hi = max(0, off - 70), min(len(raw), off + 120)
        snippet = re.sub(r"\s+", " ", raw[lo:hi]).strip()
        return ("…" if lo > lead else "") + snippet + ("…" if hi < len(raw.rstrip()) else "")
    return re.sub(r"\s+", " ", raw).strip()


def find_in(text, term):
    """Sentence of `text` containing `term` or one of its aliases (fintech = financial technology)."""
    aliases = [term] + [k for k, v in SYN.items() if v == term]
    for a in aliases:
        for variant in {a, a.rstrip("s")}:
            m = re.search(rf"\b{re.escape(variant)}\w*", text, re.I)
            if m:
                return sentence_around(text, m.start())
    return ""


def employers_in(text, names):
    found = []
    for n in names:
        m = re.search(rf"(?<![\w]){re.escape(n)}(?![\w])", text or "")
        if m:
            found.append((cv._norm_company(n), n, sentence_around(text, m.start())))
    return found


class PeopleIndex:
    def __init__(self, startups, company_index: Index):
        self.startups = startups
        self.ci = company_index
        self.employer_names = sorted(
            set(cv.BIG_COMPANIES) | {s["company"] for s in startups if len(s["company"]) > 3}, key=len, reverse=True)
        self.people = []
        for s in startups:
            for i, f in enumerate(s["founders"]):
                bio = full_bio(f)
                self.people.append({
                    "s": s, "idx": i, "f": f, "bio": bio, "bio_tokens": tokens(bio) if bio else set(),
                    "schools": schools_in(bio), "employers": employers_in(bio, self.employer_names) if bio else [],
                })
        df = Counter()
        for p in self.people:
            df.update(p["bio_tokens"])
        n = len(self.people)
        self.bio_idf = {t: math.log((n + 1) / (c + 0.5)) for t, c in df.items()}

    def rank(self, profile, prefer_hiring=True):
        company = {m["id"]: m for m in self.ci.rank(profile, prefer_hiring=prefer_hiring)}
        ptoks, disp = profile_tokens(profile)
        mine_schools = {}
        for e in profile.get("education_items") or []:
            for canon, shown, _ in schools_in(e.get("institution", "")):
                mine_schools[canon] = shown
        for line in profile.get("education", []):
            for canon, shown, _ in schools_in(line):
                mine_schools.setdefault(canon, shown)
        mine_employers = {cv._norm_company(c): c for c in profile.get("companies", []) if c}
        engineer = bool({s.lower() for s in profile.get("skills", [])} & ENGINEERING)
        out = []
        for p in self.people:
            s, f = p["s"], p["f"]
            cm = company[s["id"]]
            reasons, person = [], 0.0

            for canon, shown, sentence in p["schools"]:  # same school, strongest signal
                if canon in mine_schools:
                    person += 30
                    reasons.append({"kind": "school", "text": f"You both studied at {mine_schools[canon]}.", "evidence": sentence,
                                    "data": {"mine": mine_schools[canon], "theirs": shown, "exact": True}})
                    break
            else:  # same family (two IITs, two NITs) is weaker but real
                fam = next(((c, sh, sen) for c, sh, sen in p["schools"] for m in mine_schools
                            if c.split()[0] == m.split()[0] and c.split()[0] in ("iit", "nit", "iiit", "iim", "bits")), None)
                if fam:
                    person += 5
                    mine = next(v for k, v in mine_schools.items() if k.split()[0] == fam[0].split()[0])
                    both = f" ({mine} / {fam[1]})" if " " in fam[1] and " " in mine else ""
                    reasons.append({"kind": "school", "text": f"You both studied at an {fam[0].split()[0].upper()}{both}.",
                                    "evidence": fam[2], "data": {"mine": mine, "theirs": fam[1], "exact": False,
                                                                 "family": fam[0].split()[0].upper()}})

            shared_emp = [(n, sen) for key, n, sen in p["employers"] if key in mine_employers]
            for name, sentence in shared_emp[:2]:
                person += 14
                reasons.append({"kind": "employer", "text": f"You both worked at {name}.", "evidence": sentence,
                                "data": {"name": name}})

            if p["bio_tokens"]:  # topics in *their* words
                hits = {}
                vocab = domain_vocab()
                for pk, pset in ptoks.items():
                    if pk == "education":  # schools are handled above; avoid duplicate reasons
                        continue
                    for tk in pset & p["bio_tokens"]:
                        idf = self.bio_idf.get(tk, 0)
                        if idf < 1.0 or (pk != "interests" and " " not in tk and tk not in vocab):
                            continue
                        gain = idf * PROFILE_WEIGHT[pk] * 1.3 * (1.6 if " " in tk else 1.0)
                        if tk not in hits or gain > hits[tk][0]:
                            hits[tk] = (gain, tk, pk)
                kept = []
                for h in sorted(hits.values(), key=lambda h: (-len(h[1].split()), -h[0])):
                    if not any(h[1] in k[1] for k in kept):
                        kept.append(h)
                kept.sort(key=lambda h: -h[0])
                for gain, term, pk in kept:
                    evidence = find_in(p["bio"], term)
                    if not evidence or len([r for r in reasons if r["kind"] == "topic"]) >= 2:
                        continue  # no evidence in their own words, no reason
                    if term == "hiring" and re.search(r"\bhiring\b.{0,40}\b(engineers?|MTS|FDEs?|developers?|designers?|interns?|talent|team|for)\b", evidence, re.I):
                        continue  # a job ad, not the hiring industry
                    person += gain
                    item = disp.get(term, "") if pk in ("interests", "skills") else ""
                    shown = item if item and len(item.split()) <= 3 else term
                    why = {"interests": f"They mention {shown}, one of your interests.",
                           "answers": f"They mention {shown}, which is what you said you want.",
                           "skills": f"They work with {shown}, a skill you have.",
                           "experience": f"Their bio overlaps with your experience in {shown}."}[pk]
                    reasons.append({"kind": "topic", "text": why, "evidence": evidence, "data": {"term": shown, "pk": pk}})

            if engineer and "CTO" in f["title"]:
                person += 1.0
                reasons.append({"kind": "role", "text": "They are the CTO, and you list engineering skills.", "evidence": ""})

            for r in [r for r in cm["reasons"] if "founder’s bio mentions" not in r][:2]:  # company fit, stage, location
                reasons.append({"kind": "company", "text": r, "evidence": ""})
            if s["hiring"]:
                reasons.append({"kind": "hiring", "text": f"{s['company']} is hiring now.", "evidence": ""})

            score = 0.6 * cm["fit_score"] + (cm["match_score"] - cm["fit_score"]) + person
            out.append({
                "id": f"{s['id']}:{p['idx']}", "startup_id": s["id"], "idx": p["idx"], "name": f["name"],
                "title": TITLE_NICE.get(f["title"], f["title"]), "company": s["company"], "one_liner": s["one_liner"],
                "hiring": s["hiring"], "location": s["location"], "team_size": s["team_size"],
                "linkedin": f["linkedin"], "has_bio": bool(p["bio"]), "score": round(score, 2),
                "shared_with_you": [r["kind"] for r in reasons if r["kind"] in ("school", "employer")],
                "reasons": reasons[:6],
            })
        out.sort(key=lambda r: (-r["score"], r["company"], r["idx"]))
        top = out[0]["score"] or 1
        for r in out:
            r["match_pct"] = max(0, round(100 * r["score"] / top))
        return out
