"""Founder email discovery + verification, using only free, public signals.

Pipeline (cheapest evidence first):
  1. Domain      - company website -> registrable domain.
  2. Mail check  - MX records: does the domain receive mail at all? Which provider (Google / Microsoft / other)?
  3. Candidates  - the 8 patterns real startups use (first@, first.last@, f.last@ ...), ranked by
                   priors from the pattern we have *observed* at that domain, else global priors.
  4. Verify      - SMTP RCPT probe against the domain's MX, plus a random-address catch-all probe.
                   Needs outbound port 25 (blocked on most home / PaaS networks) - when blocked we say
                   so and return status "unverified", never a fake "valid".
No email is ever sent. Nothing here is called automatically for real founders: it is an explicit,
user-triggered lookup shown with its confidence.
"""
import re
import secrets
import smtplib
import socket
from urllib.parse import urlparse

import dns.exception
import dns.resolver

# Global priors for Indian startups (share of companies using the pattern). Documented estimates -
# they are re-estimated from confirmed addresses as the dataset grows (see methodology doc).
PATTERN_PRIORS = [
    ("{first}", 0.34), ("{first}.{last}", 0.26), ("{f}{last}", 0.12), ("{first}{last}", 0.09),
    ("{f}.{last}", 0.07), ("{first}_{last}", 0.04), ("{last}", 0.04), ("{first}{l}", 0.04),
]
TWO_PART_TLDS = {"co.in", "org.in", "net.in", "co.uk", "com.au", "ac.in"}


def domain_of(website):
    host = urlparse(website if "//" in website else "//" + website).hostname or ""
    host = host.lower().removeprefix("www.")
    parts = host.split(".")
    if len(parts) > 2:
        keep = 3 if ".".join(parts[-2:]) in TWO_PART_TLDS else 2
        host = ".".join(parts[-keep:])
    return host


def mx_info(domain):
    try:
        recs = sorted(dns.resolver.resolve(domain, "MX", lifetime=5), key=lambda r: r.preference)
    except (dns.exception.DNSException, Exception):
        return {"ok": False, "hosts": [], "provider": "none"}
    hosts = [str(r.exchange).rstrip(".") for r in recs]
    blob = " ".join(hosts).lower()
    provider = ("google" if "google" in blob or "gmail" in blob else
                "microsoft" if "outlook" in blob or "protection.outlook" in blob else
                "zoho" if "zoho" in blob else "other")
    return {"ok": True, "hosts": hosts, "provider": provider}


def _clean(s):
    return re.sub(r"[^a-z]", "", s.lower())


def candidates(full_name, domain, observed_pattern=None):
    parts = [_clean(p) for p in full_name.split() if _clean(p)]
    if len(parts) < 2:
        first, last = (parts[0] if parts else ""), ""
    else:
        first, last = parts[0], parts[-1]
    out = []
    for pat, prior in PATTERN_PRIORS:
        if "{last}" in pat or "{l}" in pat:
            if not last:
                continue
        local = pat.format(first=first, last=last, f=first[:1], l=last[:1])
        p = 0.9 if observed_pattern == pat else prior * (0.5 if observed_pattern else 1)
        out.append({"email": f"{local}@{domain}", "pattern": pat, "prior": round(p, 2)})
    return sorted(out, key=lambda c: -c["prior"])


_PORT25 = {}


def port25_open(host, timeout=3):
    """Outbound port 25 is a property of the network, not the host: remember the answer."""
    if "open" not in _PORT25:
        try:
            with socket.create_connection((host, 25), timeout=timeout):
                _PORT25["open"] = True
        except OSError:
            _PORT25["open"] = False
    return _PORT25["open"]


def smtp_probe(address, mx_host, helo="verify.example.org", sender="probe@example.org"):
    """Return 'accepted' | 'rejected' | 'unknown'. Never sends a message (stops before DATA)."""
    try:
        with smtplib.SMTP(mx_host, 25, timeout=8) as s:
            s.helo(helo)
            s.mail(sender)
            code, _ = s.rcpt(address)
            return "accepted" if code in (250, 251) else "rejected" if 500 <= code < 560 else "unknown"
    except (OSError, smtplib.SMTPException):
        return "unknown"


def find(full_name, website, observed_pattern=None, probe=True):
    domain = domain_of(website)
    mx = mx_info(domain)
    result = {"name": full_name, "domain": domain, "mx": mx, "candidates": [], "smtp": "not_run", "notes": []}
    if not mx["ok"]:
        result["notes"].append("Domain has no MX records, so it cannot receive mail. Do not use it.")
        return result
    cands = candidates(full_name, domain, observed_pattern)
    result["candidates"] = cands
    if not probe:
        return result
    if not port25_open(mx["hosts"][0]):
        result["smtp"] = "blocked"
        result["notes"].append("Outbound port 25 is blocked on this network, so mailbox-level checks were not run. "
                               "Run from a VPS with port 25 open to verify.")
        return result
    random_addr = f"{secrets.token_hex(6)}@{domain}"
    catch_all = smtp_probe(random_addr, mx["hosts"][0]) == "accepted"
    result["catch_all"] = catch_all
    for c in cands:
        verdict = smtp_probe(c["email"], mx["hosts"][0])
        c["smtp"] = verdict
        c["confidence"] = ("low (catch-all domain accepts anything)" if catch_all and verdict == "accepted"
                           else "high" if verdict == "accepted" else "rejected" if verdict == "rejected" else "unknown")
    result["smtp"] = "run"
    if mx["provider"] in ("google", "microsoft"):
        result["notes"].append(f"{mx['provider'].title()} often hides mailbox existence; treat 'unknown' as unconfirmed.")
    return result


def _name_parts(name):
    p = [re.sub(r"[^a-z]", "", x.lower()) for x in name.split()]
    p = [x for x in p if x]
    return (p[0], p[-1]) if len(p) > 1 else (p[0] if p else "", "")


def assess(full_name, website, probe=False, max_pages=14, signal_candidates=3):
    """The whole evidence pipeline for one founder, with an honest label.

    status: published (the company lists this person's address), confirmed (owner-published PGP key),
    likely (a Gravatar exists, or the company's own named addresses share one pattern), guess (only the
    domain's mail setup and global priors), unusable (the domain cannot receive mail).
    Crawls the company's own pages politely (robots.txt, 1 request/second). Never sends mail."""
    from . import evidence  # local import: keeps the module light for callers that only need candidates()
    domain = domain_of(website)
    mx = mx_info(domain)
    out = {"name": full_name, "domain": domain, "mx": mx, "status": "unusable", "best": None, "why": "",
           "candidates": [], "company_published": [], "named_published": [], "pattern_observed": None,
           "company_shape": None, "pages_read": [], "robots_blocked": [], "smtp": "not_run", "notes": []}
    if not mx["ok"]:
        out["why"] = "Domain has no mail servers"
        out["notes"].append("Domain has no MX records, so it cannot receive mail. Do not use it.")
        return out
    ev = evidence.site_emails(website, domain, max_pages=max_pages)
    named = {a: p for a, p in ev["emails"].items() if evidence.classify(a) == "named"}
    shape = evidence.dominant_shape(named)
    first, last = _name_parts(full_name)
    observed = next((evidence.infer_pattern(a, first, last) for a in named
                     if evidence.infer_pattern(a, first, last)), None) or shape
    cands = candidates(full_name, domain, observed)
    for c in cands[:signal_candidates]:
        c["gravatar"] = evidence.gravatar(c["email"])
        c["pgp"] = evidence.pgp(c["email"])
    direct = next((a for a in named if first and a.split("@")[0].startswith(first)), None)
    top = cands[0] if cands else None
    if direct:
        status, why = "published", f"Address published on {ev['emails'][direct][0]} of the company site"
    elif any(c.get("pgp") for c in cands[:signal_candidates]):
        top = next(c for c in cands[:signal_candidates] if c["pgp"])
        status, why = "confirmed", "Owner-verified PGP key published for this exact address"
    elif any(c.get("gravatar") for c in cands[:signal_candidates]):
        top = next(c for c in cands[:signal_candidates] if c["gravatar"])
        status, why = "likely", "A public Gravatar exists for this exact address"
    elif observed:
        status, why = "likely", f"Company's own named addresses follow {observed}"
    else:
        status, why = "guess", "Only the domain's mail setup and global pattern priors support this"
    out.update(status=status, why=why, best=direct or (top["email"] if top else None), candidates=cands,
               company_published=[a for a in ev["emails"] if evidence.classify(a) == "generic"][:3] + list(named)[:3],
               named_published=list(named), pattern_observed=observed, company_shape=shape,
               pages_read=ev["pages_read"], robots_blocked=ev["blocked"])
    if probe:
        probed = find(full_name, website, observed, probe=True)
        out["smtp"] = probed["smtp"]
        out["notes"].extend(probed["notes"])
        if probed["smtp"] == "run":
            by = {c["email"]: c for c in probed["candidates"]}
            for c in cands:
                if c["email"] in by:
                    c["smtp"], c["confidence"] = by[c["email"]]["smtp"], by[c["email"]]["confidence"]
    return out
