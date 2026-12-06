"""A person's background, read from their own public bio.

Nothing is invented: entities (schools, employers, ventures, years of experience) are pulled out with the
bio sentence they came from, and the bio itself is shown verbatim, grouped by theme. When there is no bio
we say so; we never fill the gap with guesses.
"""
import re

from . import cv
from .matching import full_bio
from .people import employers_in, schools_in, sentence_around

CAP = r"[A-Z][\w&.'’-]*(?:\s+[A-Z][\w&.'’-]*){0,2}"
NOT_NAMES = {"The", "He", "She", "They", "India", "Indian", "Previously", "Prior", "Later", "Before", "Founder",
             "Co", "Our", "His", "Her", "My", "We", "At", "In", "As", "It", "This", "That", "An", "A", "CEO", "CTO",
             "Currently", "Now", "Early", "After", "During", "Years", "Year"}
FOUNDED = re.compile(rf"\b(?:co-?founded|founded)\s+(?:the\s+)?({CAP})")
WORKED = re.compile(rf"\b(?:worked|working|served|interned|previously|formerly|prior to|ex-|led \w+ at|was \w+ at)"
                    rf"[^.;]{{0,60}}?\b(?:at|with|for|in)\s+({CAP})")
EDU_WORDS = re.compile(r"\b(graduat\w*|alum\w*|b\.?tech|m\.?tech|m\.?s\b|mba|ph\.?d|degree|studied|fellowship|"
                       r"bachelor\w*|master\w*|university|institute|college|iit|nit)\b", re.I)
FOUNDER_WORDS = re.compile(r"\b(co-?found\w*|founder|founded|ceo)\b", re.I)
CAREER_WORDS = re.compile(r"\b(worked|previously|formerly|led|managed|engineer\w*|scientist|manager|head of|years?|"
                          r"experience|joined|interned|prior to|role|team)\b", re.I)


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9“\"(])|\n+", text or "")
    return [re.sub(r"\s+", " ", p).strip() for p in parts if len(p.strip()) > 3]


GENERIC = {"Data", "Engineering", "Infrastructure", "Technology", "Technologies", "Product", "Products", "Software",
           "Research", "Sales", "Marketing", "Finance", "Operations", "Management", "Design", "Strategy", "Growth",
           "Analytics", "Machine", "Artificial", "Cloud", "Security", "Business", "Consulting", "Banking", "Payments",
           "Healthcare", "Education", "Retail", "Media", "Energy", "Quantitative", "Computer", "Science", "Sciences"}


def _clean_name(n, current):
    n = n.strip(" .,'’-")
    words = n.split()
    if not words or re.search(r"['’]s?$", n) or "’s" in n or "'s" in n:
        return ""
    first = words[0]
    if (first in NOT_NAMES or n.lower() == current.lower() or cv.INSTITUTION.search(n) or len(n) < 3
            or (len(words) <= 2 and first in GENERIC)):
        return ""
    return n


def build(founder, startup, employer_names):
    bio = full_bio(founder)
    extended = bool(founder.get("bio_more"))
    out = {"has_bio": bool(bio),
           "source": ("YC profile, extended from the company website" if extended
                      else founder.get("bio_source") or "YC company profile"),
           "source_url": founder.get("bio_url") or startup.get("yc_url", ""),
           "extra_source_url": founder.get("bio_more_url", ""),
           "confirmed_on_site": founder.get("site_confirmed_url", ""), "schools": [], "employers": [],
           "ventures": [], "years": None, "topics": [], "sections": {"Education": [], "Career": [], "Founder journey": [], "More": []}}
    if not bio:
        out["sections"] = {}
        return out
    current = startup["company"]
    for _, shown, ev in schools_in(bio):
        out["schools"].append({"name": shown, "evidence": ev})
    seen = set()
    for _, name, ev in employers_in(bio, employer_names):
        if name.lower() != current.lower() and name not in seen:
            seen.add(name)
            out["employers"].append({"name": name, "evidence": ev})
    for m in WORKED.finditer(bio):
        name = _clean_name(m.group(1), current)
        if name and name not in seen and not any(name in s["name"] for s in out["schools"]):
            seen.add(name)
            out["employers"].append({"name": name, "evidence": sentence_around(bio, m.start())})
    vseen = set()
    for m in FOUNDED.finditer(bio):
        name = _clean_name(m.group(1), current)
        if name and name not in vseen and name not in seen:
            vseen.add(name)
            out["ventures"].append({"name": name, "evidence": sentence_around(bio, m.start())})
    y = re.search(r"(\d+)\+?\s*years", bio)
    if y:
        out["years"] = {"n": int(y.group(1)), "evidence": sentence_around(bio, y.start())}
    out["topics"] = [t for t, rx in cv.INTEREST_LEXICON.items() if re.search(rx, bio, re.I)][:6]
    for s in sentences(bio):
        key = ("Education" if EDU_WORDS.search(s) and (schools_in(s) or re.search(r"graduat|degree|alum|studied|b\.?tech|mba|ph\.?d", s, re.I))
               else "Founder journey" if FOUNDER_WORDS.search(s)
               else "Career" if CAREER_WORDS.search(s) else "More")
        out["sections"][key].append(s)
    out["sections"] = {k: v for k, v in out["sections"].items() if v}
    return out
