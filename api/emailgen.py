"""Personalised, *grounded* cold emails, built from what the user and THIS PERSON have in common.

The opening uses the strongest person-level reason from the ranking: same school, then same past employer,
then a topic in their own bio, then (only if nothing else) the company. Every sentence is assembled from
facts already in the user's confirmed profile or the person's public record; nothing is invented.
`fact_check()` re-verifies any text (including the user's edits): names and numbers that are not found in
those facts are flagged for the user to keep or delete. An optional local LLM may rewrite the draft, but its
output is rejected unless it passes the same check.
"""
import json
import re

from . import llm
from .matching import full_bio, tokens

IRREGULAR = {"built", "led", "ran", "wrote", "made", "won", "drove", "took", "taught", "designed", "shipped", "grew"}
SENT_END = ".!?\n"
TEMPLATE_PHRASES = ("15-minute",)  # numbers the template itself writes: not claims about anyone


# ───────────────────────── small text helpers ─────────────────────────
def _sentence(s):
    s = s.strip()
    return s if s.endswith((".", "!", "?")) else s + "."


def _clause(text, limit=150):
    """First clause of a CV bullet, so the email stays short."""
    text = re.split(r";|\s—\s|, (?:plus|with|so|decoupling|replacing)\b", text)[0].strip().rstrip(".,")
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0]


def _verb_first(text):
    """'Built X' -> 'built X' (only real past-tense verbs are lowercased, never proper nouns)."""
    first = text.split()[0] if text.split() else ""
    return first.lower() + text[len(first):] if first.lower().endswith("ed") or first.lower() in IRREGULAR else text


def clean_oneliner(text, limit=110):
    """A company one-liner that never ends in a cut-off fragment."""
    text = re.sub(r"\s+", " ", (text or "").replace("…", "")).strip()
    text = re.split(r"(?<=[a-z0-9\)])\.\s+(?=[A-Z])", text)[0].rstrip(" .,")
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(" .,")
    return text


def _a(word):
    return "an" if word[:1].lower() in "aeiou" else "a"


# ───────────────────────── opening, proof, ask ─────────────────────────
def pick_hook(person):
    for kind in ("school", "employer", "topic"):
        for r in person.get("reasons", []):
            if r["kind"] == kind:
                return r
    return None


def opening(hook, startup, founder):
    company = startup["company"]
    if hook and hook["kind"] == "school":
        d = hook["data"]
        if d["exact"]:
            return f"I noticed we both went to {d['mine']}."
        return f"I noticed you studied at {d['theirs']}. I’m from {d['mine']}, so we share an {d['family']} background."
    if hook and hook["kind"] == "employer":
        return f"I noticed we’ve both worked at {hook['data']['name']}."
    if hook and hook["kind"] == "topic":
        d = hook["data"]
        mine = "which I work with too" if d["pk"] in ("skills", "experience") else "which is an area I care about"
        return f"Your bio mentions {d['term']}, {mine}, and it’s part of why {company} caught my eye."
    one = clean_oneliner(startup.get("one_liner", ""))
    one = re.sub(rf"^{re.escape(company)}\s+(is|are)\s+", "", one, flags=re.I)
    return f"I came across {company}" + (f" ({one})" if one else "") + " and wanted to reach out."


def proof_point(profile, want_terms):
    """Two true sentences: where they recently worked, and one relevant thing they actually did."""
    want = set().union(*(tokens(t) for t in want_terms)) if want_terms else set()
    roles = profile.get("roles") or []
    lead = ""
    if roles and roles[0].get("company"):
        r = roles[0]
        when = "I’m currently" if (r.get("end") or "").lower() in ("present", "current", "ongoing", "now") else "I recently worked"
        title = r.get("title") or ""
        lead = (f"{when} as {_a(title)} {title} at {r['company']}" if title else f"{when} at {r['company']}")
        lead = lead.replace("I’m currently as", "I’m currently working as")
    elif profile.get("experience"):
        lead = f"Most recently: {profile['experience'][0]}"
    # every candidate example keeps its own source, so we never pin an achievement on the wrong employer
    pool = [(b, f"At {r['company']}," if r.get("company") else "In a previous role,")
            for r in roles for b in r.get("bullets", [])]
    pool += [(b, f"In {p['name']},") for p in profile.get("projects", []) for b in p.get("bullets", [])]
    if not pool:
        pool = [(h, "In my work,") for h in profile.get("highlights", [])]
    best, src, score = None, "", 0
    for text, source in pool:
        s = len(tokens(text) & want)
        if s > score:
            best, src, score = text, source, s
    if best is None and pool and not want:
        best, src = pool[0]  # most recent role's first achievement
    proof = ""
    if best and roles and roles[0].get("company") and src == f"At {roles[0]['company']},":
        src = "There,"  # don't repeat the employer named in the previous sentence
    if best:
        c = _verb_first(_clause(best))
        proof = f"{src} I {c}." if c[:1].islower() else f"{src} {c}."
    elif profile.get("projects"):
        p = profile["projects"][0]
        proof = f"I also built {p['name']}" + (f": {p['tagline']}" if p.get("tagline") else "") + "."
    return " ".join(x for x in (_sentence(lead) if lead else "", proof) if x) or \
        "I’m early in my career and keen to learn by building."


def ask(profile, startup):
    looking = [x.lower() for x in (profile.get("answers") or {}).get("looking_for", [])]
    want = "an internship" if "internship" in looking else "a full-time role" if "full-time" in looking else \
        "a contract role" if "contract" in looking else ""
    company = startup["company"]
    if startup.get("hiring") and want:
        return f"I saw {company} is hiring. I’m looking for {want} and would love to be considered, or to do a small trial project first."
    if want:
        return f"I’m looking for {want}. Would you be open to a 15-minute chat about where help is needed?"
    return "Would you be open to a 15-minute chat, or can I send a short note on how I could help?"


def subject(hook, startup):
    c = startup["company"]
    if hook and hook["kind"] == "school":
        d = hook["data"]
        return f"Fellow {d['mine']} — question about {c}" if d["exact"] else f"{d['family']} connection — question about {c}"
    if hook and hook["kind"] == "employer":
        return f"Fellow {hook['data']['name']} — question about {c}"
    if hook and hook["kind"] == "topic":
        return f"{hook['data']['term'][:1].upper() + hook['data']['term'][1:]} at {c}"
    return f"Question about {c}"


def deterministic(profile, startup, founder, person):
    hook = pick_hook(person)
    first = founder["name"].split()[0]
    want = [r["data"]["term"] for r in person.get("reasons", []) if r["kind"] == "topic"]
    body = (f"Hi {first},\n\n{opening(hook, startup, founder)}\n\n{proof_point(profile, want)}\n\n"
            f"{ask(profile, startup)}\n\nThanks,\n{profile.get('name') or ''}".rstrip())
    return {"subject": subject(hook, startup), "body": body,
            "hook": {"kind": hook["kind"], "text": hook["text"], "evidence": hook.get("evidence", "")} if hook else
                    {"kind": "company", "text": f"No shared school, employer or topic found, so it opens with {startup['company']}.", "evidence": ""}}


# ───────────────────────── fact check ─────────────────────────
def allowed_text(profile, startup, founder):
    """Everything the email is allowed to state: the user's confirmed profile + this person's public record."""
    parts = [json.dumps(profile, ensure_ascii=False), startup["company"], startup.get("one_liner", ""),
             startup.get("description", ""), " ".join(startup.get("tags", [])), startup.get("batch", ""),
             startup.get("location", ""), str(startup.get("team_size") or ""), founder["name"], founder.get("title", ""),
             full_bio(founder)]
    return re.sub(r"\s+", " ", " ".join(parts)).lower()


def _in_allowed(tok, allowed):
    """Names match as substrings (Foundry in 'Foundry Labs'). Numbers must match as whole figures, so a lone 9
    is not backed by the 9 in '2019', and $9M is not backed by a plain 9."""
    t = tok.lower()
    if not re.search(r"\d", t):
        return t in allowed
    return re.search(r"(?<![\w.,$₹€£])" + re.escape(t) + r"(?![\w])", allowed) is not None


def fact_check(text, profile, startup, founder):
    """Names and numbers in `text` that appear nowhere in the allowed facts. Ordinary capitalised words at the
    start of a sentence are ignored; acronyms, CamelCase names and numbers are always checked."""
    allowed = allowed_text(profile, startup, founder)
    for phrase in TEMPLATE_PHRASES:
        text = text.replace(phrase, "quick")
    flags, seen = [], set()
    for m in re.finditer(r"\b[A-Z][A-Za-z0-9&.'’-]*\b|[$₹€£]?\b\d[\d,.]*(?:%|\+|\s?(?:[kKmMbB]|cr|lakh|crore)\b)?(?![A-Za-z\d])", text):
        tok = m.group(0).strip(".,'’-")
        if not tok or re.fullmatch(r"[A-Z](\.[A-Z])+", tok) or tok in seen or tok in ("I", "I’m", "I'm", "I’ve", "I'd", "I’d", "I’ll"):
            continue
        prev = text[:m.start()].rstrip(" ")
        starts_sentence = not prev or prev[-1] in SENT_END
        plain_word = bool(re.fullmatch(r"[A-Z][a-z]+", tok))
        if (starts_sentence and plain_word) or (plain_word and tok.lower() in {"hi", "thanks", "best", "hello", "regards"}):
            continue
        if _in_allowed(tok, allowed):
            continue
        seen.add(tok)
        lo = max(0, m.start() - 30)
        flags.append({"text": tok, "kind": "number" if tok[0].isdigit() else "name",
                      "context": ("…" if lo else "") + text[lo:m.end() + 25].replace("\n", " ").strip() + "…"})
    return flags


def generate(profile, startup, founder, person):
    draft = deterministic(profile, startup, founder, person)
    draft["method"] = "template"
    prompt = (
        "Rewrite this cold email to sound natural and warm. Max 110 words. Keep it truthful: do NOT add any "
        "company, school, product, number or claim that is not already in the draft.\n\n"
        f"DRAFT:\n{draft['body']}\n\nReply with only the email body."
    )
    rewritten = llm.generate(prompt, timeout=45)
    if rewritten and len(rewritten.split()) <= 160:
        if not fact_check(rewritten, profile, startup, founder):
            draft["body"], draft["method"] = rewritten, f"{llm.MODEL} (fact-checked)"
        else:
            draft["method"] = "template (LLM rewrite rejected: unsupported claims)"
    return draft
