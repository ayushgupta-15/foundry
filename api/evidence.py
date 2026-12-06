"""Public-evidence signals for founder email discovery. Every request is polite and rule-abiding:
robots.txt is honoured, 1 request per second per host, identifiable User-Agent, tiny page budget.

Signals:
  site_emails()  addresses a company itself publishes on its own pages (contact/about/team/careers/legal).
                 A *named* address (e.g. priya.s@acme.com) reveals the company's real naming pattern.
  gravatar()     does a public Gravatar exist for the exact address? (hash lookup; returns yes/no only)
Deliberately NOT used: GitHub commit emails (GitHub's acceptable-use policy forbids harvesting them for
outreach), scraping LinkedIn, breach data, or login-gated endpoints that leak mailbox existence.
"""
import hashlib
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
import urllib.parse
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

UA = "FoundryOutreachResearch/0.1 (student assignment; polite, honours robots.txt)"
PATHS = ["/", "/contact", "/contact-us", "/about", "/about-us", "/team", "/careers", "/privacy", "/privacy-policy", "/terms"]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
JUNK_LOCAL = {"example", "email", "name", "you", "user", "yourname", "john", "jane"}
GENERIC = {"hello", "hi", "contact", "support", "info", "careers", "jobs", "hr", "team", "press", "media", "sales",
           "help", "admin", "legal", "privacy", "grievance", "founders", "partnerships", "business", "care",
           "feedback", "enquiry", "inquiry", "hiring", "talent", "recruitment", "compliance", "dpo", "abuse"}
_last = {}


CACHE = Path(__file__).resolve().parent.parent / ".cache" / "web"


def _get(url, timeout=10):
    CACHE.mkdir(parents=True, exist_ok=True)
    cf = CACHE / hashlib.md5(url.encode()).hexdigest()
    if cf.exists():
        return cf.read_text()
    text = _fetch(url, timeout)
    cf.write_text(text)
    return text


def _fetch(url, timeout=10):
    host = urlparse(url).netloc
    wait = 1.0 - (time.time() - _last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if "html" not in (r.headers.get("Content-Type") or ""):
            return ""
        return r.read(400_000).decode("utf-8", "ignore")


def allowed(site, path):
    rp = RobotFileParser()
    try:
        rp.parse(_get(urljoin(site, "/robots.txt")).splitlines())
    except Exception:
        return True  # no readable robots.txt = no restrictions stated
    return rp.can_fetch(UA, urljoin(site, path))


DISCOVER = re.compile(r"/(team|people|leadership|press|media|news|blog|careers?|jobs?|life|culture|about|story)", re.I)


def clean_addr(addr):
    """Scrape noise: JSON escapes (u003e), numbered prefixes (1-hello@), trailing dots."""
    addr = addr.lower().strip(".")
    addr = re.sub(r"^(?:u00[0-9a-f]{2})+", "", addr)
    return re.sub(r"^\d+-", "", addr)


def site_emails(website, domain, max_pages=14):
    """Return {'emails': {addr: [pages]}, 'pages_read': [...], 'blocked': [...]}"""
    out = {"emails": {}, "pages_read": [], "blocked": []}
    site = website if website.startswith("http") else "https://" + website
    rp = RobotFileParser()
    try:
        rp.parse(_get(urljoin(site, "/robots.txt")).splitlines())
    except Exception:
        rp = None
    found_links = []
    queue = list(PATHS)
    while queue and len(out["pages_read"]) < max_pages:
        path = queue.pop(0)
        if not queue and found_links and not out.get("expanded"):
            out["expanded"] = True  # after the fixed paths, follow a few discovered team/press/blog/jobs links
            queue.extend(urlparse(u).path or "/" for u in found_links[:6])
        url = urljoin(site, path)
        if rp and not rp.can_fetch(UA, url):
            out["blocked"].append(path)
            continue
        if path in out["pages_read"]:
            continue
        try:
            html = _get(url)
        except Exception:
            continue
        if not html:
            continue
        out["pages_read"].append(path)
        text = html.replace("&#64;", "@").replace("[at]", "@").replace("(at)", "@")
        if path == "/":
            for href in re.findall(r'href=["\']([^"\'#?]+)', html):
                full = urljoin(site, href)
                if urlparse(full).netloc.removeprefix("www.") == urlparse(site).netloc.removeprefix("www.") \
                        and DISCOVER.search(urlparse(full).path) and full not in found_links:
                    found_links.append(full)
        for addr in EMAIL.findall(text):
            addr = clean_addr(addr)
            local, _, host = addr.partition("@")
            if host.endswith(domain) and local.split("+")[0] not in JUNK_LOCAL and not re.search(r"\.(png|jpg|svg|gif|webp)$", addr):
                out["emails"].setdefault(addr, []).append(path)
    return out


def classify(addr):
    local = addr.split("@")[0]
    return "generic" if local in GENERIC else "named"


def infer_pattern(addr, first, last):
    """Which of our patterns produces `addr` for this person? None if it isn't theirs."""
    local = addr.split("@")[0]
    f, l = first[:1], last[:1]
    table = {"{first}": first, "{first}.{last}": f"{first}.{last}", "{f}{last}": f"{f}{last}",
             "{first}{last}": f"{first}{last}", "{f}.{last}": f"{f}.{last}", "{first}_{last}": f"{first}_{last}",
             "{last}": last, "{first}{l}": f"{first}{l}"}
    return next((p for p, v in table.items() if v and v == local), None)


def _cached(kind, addr, fn):
    d = CACHE.parent / "lookups"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{kind}_{hashlib.md5(addr.encode()).hexdigest()}"
    if f.exists():
        return f.read_text() == "1"
    v = fn(addr)
    if v is not None:  # never cache "unknown" (rate-limit / network error)
        f.write_text("1" if v else "0")
    return v


def gravatar(addr):
    return _cached("gravatar", addr, _gravatar)


def pgp(addr):
    return _cached("pgp", addr, _pgp)


def _gravatar(addr):
    h = hashlib.md5(addr.strip().lower().encode()).hexdigest()
    try:
        _get_status = urllib.request.Request(f"https://gravatar.com/avatar/{h}?d=404", headers={"User-Agent": UA})
        with urllib.request.urlopen(_get_status, timeout=8) as r:
            time.sleep(0.5)
            return r.status == 200
    except urllib.error.HTTPError as e:
        time.sleep(0.5)
        return False if e.code == 404 else None
    except Exception:
        return None


ROLE_WORDS = {"billing", "investor", "investorrelations", "relations", "dsr", "idsp", "msa", "adpolicy", "policy",
              "queries", "grievance", "grievanceofficer", "security", "whistle", "alliances", "alliance", "disclosures",
              "disclosure", "compliance", "legal", "support", "care", "contactus", "careers", "press", "media", "sales",
              "partner", "partners", "partnership", "ads", "abuse", "noc", "dpo", "privacy", "nodal", "officer", "pr"}


def dominant_shape(addresses, minimum=2):
    """Company-wide pattern, only when >= `minimum` distinct person-like addresses agree."""
    from collections import Counter
    c = Counter(s[0] for s in (shape_of(a) for a in addresses) if s)
    return c.most_common(1)[0][0] if c and c.most_common(1)[0][1] >= minimum else None


def shape_of(addr):
    """Naming pattern revealed by a *named* address, or None. Dotted/underscored shapes are strong evidence;
    a bare single token is ambiguous (first@ vs flast@), so it is only reported as weak."""
    local = addr.split("@")[0]
    if local in GENERIC or any(w in ROLE_WORDS for w in re.split(r"[._-]", local)):
        return None
    if re.fullmatch(r"[a-z]{2,}\.[a-z]{2,}", local):
        return ("{first}.{last}", "strong")
    if re.fullmatch(r"[a-z]\.[a-z]{2,}", local):
        return ("{f}.{last}", "strong")
    if re.fullmatch(r"[a-z]{2,}_[a-z]{2,}", local):
        return ("{first}_{last}", "strong")
    return None


def _pgp(addr):
    """keys.openpgp.org: 200 only if the *owner* verified this exact address on a published key.
    Official public lookup API; returns key existence, nothing else is read."""
    try:
        req = urllib.request.Request(f"https://keys.openpgp.org/vks/v1/by-email/{urllib.parse.quote(addr)}",
                                     headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=10) as r:
            time.sleep(2.0)
            return r.status == 200
    except urllib.error.HTTPError as e:
        time.sleep(2.0 if e.code == 404 else 8.0)
        return False if e.code == 404 else None  # 429 etc. -> unknown, never "no"
    except Exception:
        return None


TEAM_PATHS = ["/team", "/about", "/about-us", "/company", "/leadership", "/people", "/our-team", "/founders",
              "/story", "/who-we-are", "/"]
TEAM_LINK = re.compile(r"/(team|about|about-us|company|leadership|people|our-team|founders?|story|who-we-are|meet)\b", re.I)


def crawl_team_pages(website, max_pages=8):
    """Fetch a company's own team/about pages: honours robots.txt, 1 req/s/host, cached. -> [(url, html)]"""
    site = website if website.startswith("http") else "https://" + website
    rp = RobotFileParser()
    try:
        rp.parse(_get(urljoin(site, "/robots.txt")).splitlines())
    except Exception:
        rp = None
    pages, seen, queue = [], set(), [urljoin(site, p) for p in TEAM_PATHS]
    discovered = False
    while queue and len(pages) < max_pages:
        url = queue.pop(0)
        key = urlparse(url).path.rstrip("/") or "/"
        if key in seen or (rp and not rp.can_fetch(UA, url)):
            continue
        seen.add(key)
        try:
            html = _get(url)
        except Exception:
            continue
        if not html:
            continue
        pages.append((url, html))
        if key == "/" and not discovered:
            discovered = True  # follow team/about links found on the homepage
            host = urlparse(site).netloc.removeprefix("www.")
            for href in re.findall(r'href=["\']([^"\'#?]+)', html):
                full = urljoin(site, href)
                if urlparse(full).netloc.removeprefix("www.") == host and TEAM_LINK.search(urlparse(full).path):
                    queue.insert(0, full)
    return pages
