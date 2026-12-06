"""Find what a company's own public team/about page says about a named founder.

Pure functions (no network) so they can be tested. Strategy, strictest first:
  1. schema.org Person (JSON-LD) whose name matches  -> its description
  2. a short heading that is the person's name, followed by a descriptive paragraph
  3. a paragraph that names the person and talks about *them* (he/she/is/previously...)
Company marketing copy ("We are...", "Our mission...") is never taken as a person's bio.
"""
import json
import re
from html.parser import HTMLParser

BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "br", "tr", "td", "th",
         "blockquote", "header", "dd", "dt", "figcaption"}
SKIP = {"script", "style", "noscript", "svg", "head", "nav", "footer", "form", "button", "iframe", "select"}
BOILER = re.compile(r"cookie|privacy policy|terms of|all rights reserved|©|subscribe|sign up|log ?in|newsletter|"
                    r"javascript|enable|accept all", re.I)


class _Blocks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.cur, self.skip, self.ld, self.in_ld = [], [], 0, [], False

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        if tag == "script" and dict(attrs).get("type") == "application/ld+json":
            self.in_ld = True
        if tag in BLOCK:
            self.flush()

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        if tag == "script":
            self.in_ld = False
        if tag in BLOCK:
            self.flush()

    def handle_data(self, data):
        if self.in_ld:
            self.ld.append(data)
        elif not self.skip:
            self.cur.append(data)

    def flush(self):
        t = re.sub(r"\s+", " ", "".join(self.cur)).strip()
        self.cur = []
        if t:
            self.blocks.append(t)


def parse(html):
    """-> (text blocks in document order, schema.org Person objects)"""
    p = _Blocks()
    try:
        p.feed(html or "")
        p.close()
    except Exception:
        pass
    p.flush()
    people = []

    def walk(o):
        if isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            t = o.get("@type")
            if t == "Person" or (isinstance(t, list) and "Person" in t):
                people.append(o)
            for v in o.values():
                if isinstance(v, (list, dict)):
                    walk(v)
    for raw in p.ld:
        try:
            walk(json.loads(raw))
        except ValueError:
            pass
    return p.blocks, people


def _tokens(name):
    return [t for t in re.findall(r"[a-z]+", name.lower()) if len(t) > 1]


def names(block, name):
    """Does `block` mention this person (first and last name, in order)?"""
    t = _tokens(name)
    if not t:
        return False
    low = block.lower()
    if len(t) == 1:
        return bool(re.search(rf"\b{t[0]}\b", low))
    return bool(re.search(rf"\b{t[0]}\b.{{0,25}}\b{t[-1]}\b", low))


def _name_like(block):
    w = block.split()
    return 2 <= len(w) <= 4 and all(x[:1].isupper() and re.fullmatch(r"[A-Za-z.'’-]+", x) for x in w)


def _trim(text, limit=700):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "))
    return cut[: end + 1] if end > 200 else cut.rsplit(" ", 1)[0] + "…"


PERSON_SIGNS = re.compile(
    r"\b(he|she|his|her|they|their|graduate|alum\w*|ex-|previously|formerly|worked|years?|founded|co-?founder|founder|"
    r"led|leads|heads|oversees|manages|managed|built|studied|degree|b\.?tech|mba|ph\.?d|experience|ceo|cto|coo|cfo|"
    r"prior to|before (?:this|founding|joining)|began his|began her|holds)\b", re.I)


def _is_company_copy(b):
    """Marketing / product copy or boilerplate: first-person plural, second person, or nothing person-like."""
    b = b.strip()
    return (bool(re.match(r"(we|our|at [A-Z]|join|welcome|about us|the (founder|team|company|profile)\b)", b, re.I))
            or bool(re.search(r"\b(profile|page|section) (covers|describes|lists|shows)\b", b, re.I)) or bool(BOILER.search(b))
            or bool(re.search(r"\byou(r)?\b", b, re.I)) or not PERSON_SIGNS.search(b))


def find_person(blocks, ld_people, name):
    """-> {"confirmed": bool, "bio": str, "how": str}  ("confirmed" = the name is on this page at all)"""
    out = {"confirmed": False, "bio": "", "how": ""}
    for p in ld_people:
        if isinstance(p.get("name"), str) and names(p["name"], name):
            out["confirmed"] = True
            d = p.get("description")
            if isinstance(d, str) and len(d) >= 50 and not _is_company_copy(d):
                return {**out, "bio": _trim(d), "how": "schema.org Person"}
    first = _tokens(name)[0] if _tokens(name) else ""
    for i, b in enumerate(blocks):
        if not names(b, name):
            continue
        out["confirmed"] = True
        if len(b.split()) <= 8:  # a heading / caption with the name: the description follows it
            for nb in blocks[i + 1: i + 7]:
                if _name_like(nb) and not names(nb, name):
                    break  # next person's heading
                if len(nb) >= 50 and not _is_company_copy(nb):
                    return {**out, "bio": _trim(nb), "how": "heading + paragraph"}
        elif 80 <= len(b) <= 1200 and not _is_company_copy(b) and re.search(
                rf"\b(he|she|his|her|they|their)\b|\b{first}\b (is|was|has|leads|led|previously|worked|studied|graduated|holds|founded|started|began|built)",
                b, re.I):
            return {**out, "bio": _trim(b), "how": "paragraph about them"}
    return out
