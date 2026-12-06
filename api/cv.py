"""CV -> structured facts the rest of the app is allowed to use.

Design: deterministic rules do the structure (sections, roles, dates, degrees) because CVs are
formatted text, not prose. A small open NLP model (spaCy) and our own startup database help with
names the rules can't know. An optional local LLM may add more, but only strings that literally
appear in the CV are accepted. Every extracted fact carries the CV line it came from ("evidence"),
so the UI can show *why* the tool believes it, and the user corrects anything wrong.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from . import llm

# ───────────────────────── text normalisation ─────────────────────────
BULLETS = "•●▪◦‣·∙*"
LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "’": "'", "“": '"', "”": '"'}
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DATE = rf"(?:{MON}\s+\d{{4}}|\d{{1,2}}/\d{{4}}|\d{{4}})"
RANGE = re.compile(rf"({DATE})\s*(?:–|—|-|to)\s*({DATE}|present|current|ongoing|now)", re.I)
SINGLE = re.compile(rf"\b({DATE})\b", re.I)

SECTIONS = {
    "experience": {"experience", "work experience", "professional experience", "employment", "internships",
                   "internship experience", "work history", "industry experience", "experience internships"},
    "education": {"education", "academic background", "academics", "qualifications", "education qualifications"},
    "projects": {"projects", "personal projects", "academic projects", "selected projects", "key projects"},
    "skills": {"skills", "technical skills", "skills and tools", "skills tools", "core competencies", "tech stack",
               "technologies", "skills technologies"},
    "interests": {"interests", "hobbies", "interests and hobbies", "areas of interest"},
    "other": {"achievements", "awards", "certifications", "positions of responsibility", "extracurricular",
              "extracurriculars", "leadership", "summary", "objective", "profile", "about me", "publications",
              "courses", "coursework", "volunteering", "honors", "honours", "responsibilities"},
}
HEADING = {alias: key for key, aliases in SECTIONS.items() for alias in aliases}

TITLE_RE = re.compile(r"\b(intern(?:ship)?|engineer(?:ing)?|developer|development|analyst|manager|lead|founder|"
                      r"co-?founder|designer|associate|scientist|consultant|researcher|head|director|officer|trainee|"
                      r"apprentice|sde|swe|cto|ceo|member|volunteer|fellow|assistant|specialist|architect|tester|"
                      r"executive|coordinator|representative|ambassador|mentor|tutor)\b", re.I)
COMPANY_SUFFIX = re.compile(r"\b(pvt|ltd|llp|inc|llc|corp|technologies|technology|labs|solutions|systems|ventures|"
                            r"studios?|private|limited)\b\.?", re.I)
LOCATION_TAIL = re.compile(r"(?:\s+(?:remote|hybrid|on-?site)(?:\s*/\s*(?:remote|hybrid|on-?site))*)\s*$", re.I)
CITIES = {"remote", "hybrid", "bengaluru", "bangalore", "delhi", "new delhi", "gurugram", "gurgaon", "noida", "mumbai",
          "pune", "hyderabad", "chennai", "kolkata", "india", "ahmedabad", "jaipur", "chandigarh", "jammu", "kochi",
          "indore", "lucknow", "j&k", "usa", "uk", "singapore", "london", "san francisco", "new york"}
DEGREE = re.compile(r"\b(b\.?\s?tech|m\.?\s?tech|b\.?e\b|m\.?e\b|b\.?sc|m\.?sc|bca|mca|mba|bba|b\.?com|m\.?com|ph\.?d|"
                    r"bachelor[^,;]*|master[^,;]*|diploma[^,;]*|class\s+(?:xii|x|12|10)|(?:higher )?secondary|"
                    r"senior secondary|intermediate)\b", re.I)
INSTITUTION = re.compile(r"\b(university|institute|college|school|academy|iit|nit|iiit|bits|polytechnic|iim|"
                         r"vidyalaya|campus)\b", re.I)

# ───────────────────────── vocabularies ─────────────────────────
SKILL_VOCAB = """javascript typescript python java go golang rust c c++ c# kotlin swift sql html css bash
react react.js next.js node.js express fastapi django flask spring vue angular svelte tailwind redux graphql rest
jwt oauth websockets grpc microservices postgresql mysql sqlite mongodb redis qdrant elasticsearch kafka rabbitmq
docker kubernetes terraform aws gcp azure vercel linux git github github-actions ci/cd pytest vitest jest
pandas numpy scikit-learn pytorch tensorflow langchain llm rag embeddings machine-learning deep-learning
nlp computer-vision figma flutter android ios firebase supabase prisma sqlalchemy sqlglot
tableau excel power-bi leetcode data-structures algorithms""".split()

INTEREST_LEXICON = {
    "artificial intelligence": r"\b(llm|embeddings?|rag|retrieval|language model|machine learning|neural|generative|gpt|transformers?|ai\b)",
    "hiring": r"\b(job (?:aggregation|matching|board|listing)s?|resume|recruit\w*|hiring|applicants?|talent)\b",
    "gaming": r"\b(game|games|gaming|chess|gameplay|esports|board-game)\b",
    "developer tools": r"\b(ci/cd|github actions|sdk|devops|developer tools?|cli|deployment pipeline)\b",
    "financial technology": r"\b(payments?|upi|fintech|trading|lending|banking|wallet|invoic\w*|stock)\b",
    "healthcare": r"\b(health\w*|clinic\w*|patients?|medical|hospital)\b",
    "education": r"\b(education\w*|students?|courses?|tutor\w*|edtech|curriculum)\b",
    "e-commerce": r"\b(e-?commerce|marketplace|checkout|shopping|storefront)\b",
    "data analytics": r"\b(analytics|dashboards?|etl|data warehouse|text-to-sql|natural-language questions)\b",
    "climate": r"\b(climate|carbon|sustainab\w*|renewable|solar|recycl\w*)\b",
}
BIG_COMPANIES = """Google Microsoft Amazon Flipkart Swiggy Zomato Paytm Infosys TCS Wipro Accenture Deloitte McKinsey
Goldman Meta Adobe Uber Ola PhonePe Razorpay CRED Zerodha Myntra Nykaa Freshworks Zoho Postman Atlassian Walmart
JPMorgan Cisco Oracle IBM Intel Nvidia Samsung Dunzo Meesho Groww Unacademy Byju's upGrad Lenskart Delhivery Rapido
Zepto Blinkit Licious ShareChat Dream11 InMobi Cognizant Capgemini HCL Salesforce Stripe""".split()
NOISE_COMPANY_SUFFIX = re.compile(r"[\s,.]*(?:pvt\.?|private|ltd\.?|limited|llp|inc\.?|llc|gr)\b", re.I)


@lru_cache(maxsize=1)
def _known_startups():
    f = Path(__file__).parent / "startups.json"
    return {_norm_company(s["company"]): s for s in json.loads(f.read_text())} if f.exists() else {}


def _norm_company(name):
    name = NOISE_COMPANY_SUFFIX.sub("", name.lower())
    return re.sub(r"[^a-z0-9]", "", name)


@lru_cache(maxsize=1)
def _nlp():
    try:
        import spacy
        return spacy.load("en_core_web_sm", disable=["lemmatizer"])
    except Exception:  # spaCy or model missing: rules still work
        return None


# ───────────────────────── helpers ─────────────────────────
def clean_text(text):
    for a, b in LIGATURES.items():
        text = text.replace(a, b)
    return text.replace("\r", "").replace("\x00", "")


def is_bullet(line):
    return bool(line) and line[0] in BULLETS or bool(re.match(r"^[-–]\s+\S", line))


def strip_bullet(line):
    return re.sub(rf"^[{re.escape(BULLETS)}\-–]\s*", "", line).strip()


def heading_of(line):
    words = re.sub(r"[^a-z& ]", " ", line.lower()).replace("&", "and")
    words = re.sub(r"\s+", " ", words).strip()
    return HEADING.get(words) if 0 < len(words.split()) <= 5 and len(line) <= 40 else None


def to_ym(token):
    token = token.lower().strip()
    if token in ("present", "current", "ongoing", "now"):
        return (9999, 12)
    m = re.match(rf"({MON})\s+(\d{{4}})", token)
    if m:
        return (int(m.group(2)), MONTHS[m.group(1)[:3]])
    m = re.match(r"(\d{1,2})/(\d{4})", token)
    if m:
        return (int(m.group(2)), int(m.group(1)))
    return (int(token), 6) if token.isdigit() else (0, 0)


def fmt_range(a, b):
    return " – ".join(x.title() for x in (a, b) if x)


def split_sections(lines):
    sections, current = {"header": []}, "header"
    for line in lines:
        key = heading_of(line)
        if key:
            current = key if key != "other" else "other"
            sections.setdefault(current, [])
        elif line.strip():
            sections.setdefault(current, []).append(line.rstrip())
    return sections


def logical_lines(lines, new_header_on_upper=True):
    """Merge wrapped bullet lines into their bullet; keep headers as separate items."""
    items = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if is_bullet(line):
            items.append({"bullet": True, "text": re.sub(r"\s*\[[^\]]*\]", "", strip_bullet(line))})
        elif items and items[-1]["bullet"] and not (line[0].isupper() and new_header_on_upper):
            items[-1]["text"] += " " + re.sub(r"\s*\[[^\]]*\]", "", line)
        else:
            items.append({"bullet": False, "text": line})
    return items


def strip_location(text):
    text = LOCATION_TAIL.sub("", text).strip(" ,;|-–—")
    head, sep, tail = text.rpartition(",")
    if sep and tail.strip().lower() in CITIES:
        text = head
    return text.strip(" ,;|-–—")


# ───────────────────────── role / education / project parsing ─────────────────────────
def parse_header(lines):
    """Header lines of one role -> company, title, dates."""
    joined = "  |  ".join(lines)
    start = end = ""
    m = RANGE.search(joined)
    if m:
        start, end = m.group(1), m.group(2)
        joined = (joined[:m.start()] + "  |  " + joined[m.end():])
    else:
        s = SINGLE.search(joined)
        if s:
            start = s.group(1)
            joined = joined[:s.start()] + "  |  " + joined[s.end():]
    joined = re.sub(r"\(\s*\)|\(\s*(?=\||$)|(?<=\s)\)", " ", joined)
    parts = [p.strip(" ,;-–—()") for p in re.split(r"\s+[—–|·]\s+|\s+-\s+|\s*\|\s*|\t|\s{2,}", joined)]
    parts = [p for p in (strip_location(p) for p in parts) if p and p.lower() not in CITIES]
    company = title = ""
    for p in parts:
        m = re.match(r"^(.*?)\s+(?:at|@)\s+(.+)$", p, re.I)
        if m and TITLE_RE.search(m.group(1)):
            title, company = title or m.group(1), company or m.group(2)
        elif "," in p and TITLE_RE.search(p.split(",")[0]) and not COMPANY_SUFFIX.search(p.split(",")[0]):
            head, tail = p.split(",", 1)
            title, company = title or head.strip(), company or strip_location(tail)
        elif COMPANY_SUFFIX.search(p) or _norm_company(p) in _known_startups() or p.split()[0] in BIG_COMPANIES:
            company = company or p
        elif TITLE_RE.search(p):
            title = title or p
        else:
            company = company or p
    return {"company": strip_location(company), "title": title, "start": start, "end": end}


def parse_roles(lines):
    items, roles, header, cur = logical_lines(lines), [], [], None

    def flush():
        nonlocal header, cur
        if cur and (cur["company"] or cur["title"]):
            roles.append(cur)
        header, cur = [], None

    for it in items:
        if it["bullet"]:
            if cur is None and header:
                cur = {**parse_header(header), "bullets": [], "evidence": header[0]}
                header = []
            if cur is not None:
                cur["bullets"].append(it["text"])
        else:
            if cur is not None:  # a header after bullets starts a new entry
                flush()
            if header and RANGE.search(it["text"]) and RANGE.search(" ".join(header)):
                cur = {**parse_header(header), "bullets": [], "evidence": header[0]}
                flush()
            header.append(it["text"])
    if cur is None and header:
        cur = {**parse_header(header), "bullets": [], "evidence": header[0]}
    flush()
    for r in roles:
        r["dates"] = fmt_range(r["start"], r["end"])
    roles.sort(key=lambda r: (to_ym(r["end"] or r["start"] or "0"), to_ym(r["start"] or "0")), reverse=True)
    return roles


def _fill_degree(cur, text):
    m = DEGREE.search(text)
    if not m:
        return
    deg = re.sub(r"\s+", " ", m.group(0)).strip()
    plain = deg.lower().startswith(("class", "bachelor", "master", "diploma", "senior", "higher", "secondary", "intermediate"))
    cur["degree"] = deg if plain else deg.replace(" ", "")
    rest = text[m.end():].strip(" ,:-–—")
    rest = re.split(r";|\(|\bcgpa\b|\bgpa\b|\d+(?:\.\d+)?\s*%", rest, 1, flags=re.I)[0]
    cur["field"] = strip_location(rest).strip(" ,;")
    g = re.search(r"(?:cgpa|gpa)\s*:?\s*([\d.]+(?:\s*/\s*\d+)?)", text, re.I) or re.search(r"(\d{2}(?:\.\d+)?\s*%)", text)
    cur["grade"] = g.group(1).replace(" ", "") if g else ""


def _take_dates(cur, text):
    m = RANGE.search(text)
    if m:
        cur["start"], cur["end"] = m.group(1), m.group(2)
        return text[:m.start()] + " " + text[m.end():]
    s = SINGLE.search(text)
    if s and not (cur["start"] or cur["end"]):
        cur["end"] = s.group(1)
        return text[:s.start()] + " " + text[s.end():]
    return text


def parse_education(lines):
    entries, cur = [], None
    for line in (l.strip() for l in lines if l.strip()):
        has_inst = bool(INSTITUTION.search(line)) and not re.match(r"^\s*class\s", line, re.I)
        if has_inst:
            if cur:
                entries.append(cur)
            cur = {"institution": "", "degree": "", "field": "", "start": "", "end": "", "grade": "", "evidence": line}
            body = _take_dates(cur, line)
            segs = [s.strip(" ,;|-–—") for s in re.split(r"\s+[—–|]\s+|\s*\|\s*|\s{3,}|,\s*(?=[A-Z])", body) if s.strip(" ,;|-–—")]
            inst = next((s for s in segs if INSTITUTION.search(s)), segs[0] if segs else "")
            cur["institution"] = strip_location(inst)
            other = ", ".join(s for s in segs if s is not inst and s != inst)
            if DEGREE.search(other):
                _fill_degree(cur, other)
        elif cur is not None and DEGREE.search(line) and not cur["degree"]:
            _fill_degree(cur, line)
            _take_dates(cur, line)
    if cur:
        entries.append(cur)
    for e in entries:
        e["level"] = "school" if re.match(r"class|senior|higher|secondary|intermediate", e["degree"], re.I) else "college"
        e["dates"] = fmt_range(e["start"], e["end"])
    return entries


def parse_projects(lines):
    items, projects, cur = logical_lines(lines), [], None
    for it in items:
        if not it["bullet"]:
            if cur is None or cur["bullets"]:
                cur = {"name": "", "tagline": "", "tech": [], "bullets": [], "links": []}
                projects.append(cur)
                text = re.sub(r"\[[^\]]*\]", "", it["text"]).strip()
                name, _, tag = text.partition(" — ")
                cur["name"], cur["tagline"] = name.strip(), tag.strip()
            else:  # second header line = tech stack
                cur["tech"] = [t.strip() for t in re.split(r",(?![^(]*\))", it["text"]) if t.strip()]
        elif cur is not None:
            cur["bullets"].append(it["text"])
    return [p for p in projects if p["name"]]


def parse_skills(lines):
    out = []
    for line in lines:
        for seg in re.split(r"\s{2,}(?=[A-Za-z][\w &/]{1,25}:)", line.strip()):
            label, sep, rest = seg.partition(":")
            body = rest if sep and len(label.split()) <= 4 else seg
            for tok in re.split(r",(?![^(]*\))|;|\||•", body):
                tok = tok.strip(" .")
                if 1 <= len(tok) <= 45 and not tok.lower().startswith("and "):
                    out.append({"name": tok, "category": label.strip() if sep else "", "evidence": seg.strip()[:110]})
    return out


# ───────────────────────── inference ─────────────────────────
def infer_interests(roles, projects, stated):
    seen = {s.lower() for s in stated}
    corpus = [(f"{p['name']} {p['tagline']}", p["name"]) for p in projects]
    corpus += [(b, p["name"]) for p in projects for b in p["bullets"]]
    corpus += [(f"{r['title']} {r['company']}", r["company"]) for r in roles]
    corpus += [(b, r["company"]) for r in roles for b in r["bullets"]]
    scored = []
    for topic, pattern in INTEREST_LEXICON.items():
        hits = [(t, src) for t, src in corpus if re.search(pattern, t, re.I)]
        if hits and topic not in seen:
            scored.append((len(hits), topic, hits[0]))
    items = [{"name": t, "source": "inferred", "evidence": f"{src}: “{text[:90]}”"}
             for _, t, (text, src) in sorted(scored, reverse=True)[:5]]
    for r in roles:  # past employers we know: inherit their market
        s = _known_startups().get(_norm_company(r["company"]))
        if s:
            for topic in {s["industry"], s["subindustry"]} - {"", "Unspecified"}:
                if topic.lower() not in seen and topic.lower() not in {i["name"].lower() for i in items}:
                    items.append({"name": topic.lower(), "source": "inferred", "evidence": f"worked at {s['company']}"})
    return items


def narrative_fallback(text):
    """No usable headings: look for known companies and institutions anywhere in the text."""
    roles, edu = [], []
    low = text.lower()
    found = {c for c in BIG_COMPANIES if re.search(rf"\b{re.escape(c.lower())}\b", low)}
    found |= {s["company"] for k, s in _known_startups().items()
              if len(k) > 4 and re.search(rf"\b{re.escape(s['company'].lower())}\b", low)}
    for m in re.finditer(r"(?:interned|worked|working|intern(?:ship)?)\s+(?:at|with|for)\s+([A-Z][\w&.'-]+(?:\s[A-Z][\w&.'-]+)?)", text):
        found.add(m.group(1))
    for c in sorted(found):
        roles.append({"company": c, "title": "", "start": "", "end": "", "dates": "", "bullets": [],
                      "evidence": "mentioned in your text"})
    nlp = _nlp()
    names = set(re.findall(r"\b(?:IIT|NIT|IIIT|BITS|IIM)\s+[A-Z][a-z]+\b|\bBITS Pilani\b", text))
    if nlp:
        names |= {e.text for e in nlp(text[:6000]).ents if e.label_ == "ORG" and INSTITUTION.search(e.text)}
    for n in sorted(names):
        edu.append({"institution": n, "degree": "", "field": "", "start": "", "end": "", "grade": "",
                    "level": "college", "dates": "", "evidence": "mentioned in your text"})
    return roles, edu


# ───────────────────────── entry point ─────────────────────────
def extract_rules(text):
    text = clean_text(text)
    lines = text.splitlines()
    sec = split_sections(lines)
    header = [l for l in sec.get("header", []) if l.strip()]
    email = (re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text) or [""])[0]
    phone = (re.search(r"(?:\+\d{1,3}[\s-]?)?\d[\d\s-]{8,13}\d", " ".join(header[:3])) or [""])[0].strip()
    links = re.findall(r"(?:https?://)?(?:www\.)?(?:github\.com|linkedin\.com/in|gitlab\.com)/[\w./-]+", text)
    name = ""
    for seg in re.split(r"\s*[|•·,]\s*", header[0]) if header else []:
        if re.fullmatch(r"[A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*){1,3}", seg.strip()) and not INSTITUTION.search(seg):
            name = seg.strip()
            break

    roles = parse_roles(sec.get("experience", []))
    education = parse_education(sec.get("education", []))
    projects = parse_projects(sec.get("projects", []))
    warnings = []
    if len(text.strip()) < 200:
        warnings.append("Very little text found. If this is a scanned PDF, paste the text instead.")
    if not roles and not education:
        roles, education = narrative_fallback(text)
        if roles or education:
            warnings.append("No clear sections found, so I looked for known companies and schools in your text. Please check.")
    if not roles:
        warnings.append("I couldn't find any work experience. Add roles below, or skip if you have none yet.")
    if not education:
        warnings.append("I couldn't find your education. Add it below.")

    skills = parse_skills(sec.get("skills", []))
    def sk(x):
        return re.sub(r"[.\- ]|js$", "", x.lower())
    have = {sk(s["name"]) for s in skills}
    body_lines = [l.strip() for l in lines if l.strip() and not heading_of(l)]
    for term in SKILL_VOCAB:
        pat = re.escape(term.replace("-", " ")).replace(r"\ ", r"[\s-]")
        found = next(((l, m) for l in body_lines if (m := re.search(rf"(?<![\w+#]){pat}(?![\w+#])", l, re.I))), None)
        hit = found[0] if found else None
        shown = found[1].group(0) if found else term
        if hit and sk(shown) not in have:
            skills.append({"name": shown, "category": "from your experience", "evidence": hit[:110]})
            have.add(sk(shown))
    if not skills:
        warnings.append("I couldn't find a skills list. Add your main skills below.")

    stated = [i.strip() for l in sec.get("interests", []) for i in re.split(r"[,;•·|]", l) if i.strip()]
    if not stated:
        m = re.search(r"(?:interested in|passionate about|keen on)\s+([^.\n]+)", text, re.I)
        stated = [i.strip() for i in re.split(r",|\band\b", m.group(1)) if i.strip()] if m else []
    interests = [{"name": s, "source": "stated", "evidence": "Your CV's interests section"} for s in stated]
    interests += infer_interests(roles, projects, stated)

    return {
        "name": name, "email": email, "phone": phone, "links": list(dict.fromkeys(links)),
        "roles": roles, "education_items": education, "projects": projects,
        "skills_items": skills, "interests_items": interests, "warnings": warnings,
        **flat_views(roles, education, projects, skills, interests),
    }


def flat_views(roles, education, projects, skills, interests):
    """Single source of truth: the flat lists matching/emails read are always derived from the structured,
    user-corrected items, never stored independently."""
    college = [e for e in education if e.get("level") == "college"] or education
    flat_edu = [f"{e.get('degree', '')}{', ' + e['field'] if e.get('field') else ''} — {e.get('institution', '')}"
                f"{' (' + e['dates'] + ')' if e.get('dates') else ''}".strip(" —") for e in college[:3]]
    flat_exp = [f"{r.get('title') or 'Role'} at {r.get('company') or 'a company'}"
                f"{' (' + r['dates'] + ')' if r.get('dates') else ''}" for r in roles[:6]]
    flat_exp += [f"Project: {p['name']}" + (f" — {p['tagline']}" if p.get("tagline") else "") for p in projects[:5]]
    highlights = [b for r in roles for b in r.get("bullets", [])[:4]] + [b for p in projects for b in p.get("bullets", [])[:3]]
    return {
        "education": flat_edu, "experience": flat_exp, "highlights": highlights[:24],
        "skills": [s["name"] for s in skills][:40], "interests": [i["name"] for i in interests][:10],
        "companies": list(dict.fromkeys(r["company"] for r in roles if r.get("company"))),
    }


LLM_PROMPT = """From this CV, list extra skills and interests the person clearly has that are NOT in this
list: {have}.
Reply ONLY with JSON {{"skills": [...], "interests": [...]}}. Use only what is written in the CV.

CV:
{cv}"""


def extract(text):
    facts = extract_rules(text)
    facts["method"] = "rules" + ("+spaCy" if _nlp() else "")
    have = ", ".join(facts["skills"][:30])
    refined = llm.generate_json(LLM_PROMPT.format(have=have, cv=clean_text(text)[:6000]))
    if isinstance(refined, dict):
        low = re.sub(r"\s+", " ", clean_text(text).lower())
        for key, items_key in (("skills", "skills_items"), ("interests", "interests_items")):
            for v in refined.get(key, []):
                if isinstance(v, str) and v.strip() and _grounded(v, low) and v.lower() not in {x.lower() for x in facts[key]}:
                    facts[items_key].append({"name": v.strip(), "category": "model-suggested",
                                             "source": "inferred", "evidence": "suggested by local model; present in CV"})
                    facts[key].append(v.strip())
        facts["method"] += f"+{llm.MODEL}"
    return facts


def _grounded(value, low_text):
    words = [w for w in re.findall(r"[a-z0-9+#.]+", value.lower()) if len(w) > 2]
    return bool(words) and sum(w in low_text for w in words) / len(words) >= 0.7
