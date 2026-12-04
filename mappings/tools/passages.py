"""Passages: highlighted clauses of a legal document (legal_documents[].passages), cited by help tips and cards.

A passage is a text-quote anchor (as in the W3C Web Annotation model): the quote and some text before and after
it. It is found again in a newer version of the document by its quote (exact), else by the closest wording
(changed), else it is missing. Standard library only.

    {"id": "data-refresh", "quote": "…", "prefix": "…", "suffix": "…", "label": "Data refresh every 30 days",
     "note": "", "issue": "data-management", "rating": "beyond", "relevant_to": ["data-retention"],
     "sha256": "<text hash of the version it was made on>", "created": "2026-12-03"}
"""

from __future__ import annotations

import difflib
import re
from urllib.parse import quote as urlquote

CONTEXT = 40  # characters of prefix and suffix
FUZZY = 0.8   # a changed passage still resembles its quote this much

# The issues of legal-analysis.md section 4 (after AWO's report for Mozilla), for grouping passages.
ISSUES = {
    "qualification": "Qualification criteria",
    "access": "Access method, clean rooms, downloading",
    "use": "Use restrictions",
    "monitoring": "Monitoring, suspension, termination",
    "rates": "Rates and quotas",
    "scraping": "Scraping",
    "sharing": "Onward sharing, replication, regulators",
    "data-management": "Data management: refresh, retention, security",
    "procedural": "Procedural duties",
    "publication": "Publication",
    "liability": "Indemnity and liability",
    "changes": "Changes to the terms",
    "governing-law": "Governing law and venue",
    "costs": "Costs, personal accounts and opt-ins",
}
# legal-analysis.md section 2: within = required by or consistent with Art. 40(12)/GDPR; beyond = goes further
# and can constrain research; unclear = vague or depends on enforcement.
RATINGS = ["within", "beyond", "unclear"]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "passage"


def make(text: str, start: int, end: int, *, label: str = "", taken: set[str] = frozenset(), **extra) -> dict:
    """A passage for text[start:end] of a document version."""
    quote = text[start:end]
    base = slug(label or " ".join(quote.split()[:6]))
    pid, n = base, 2
    while pid in taken:
        pid, n = f"{base}-{n}", n + 1
    return {"id": pid, "quote": quote, "prefix": text[max(0, start - CONTEXT):start], "suffix": text[end:end + CONTEXT],
            "label": label, **extra}


def _context_score(text: str, start: int, end: int, p: dict) -> float:
    pre, suf = p.get("prefix", ""), p.get("suffix", "")
    a = difflib.SequenceMatcher(None, text[max(0, start - len(pre)):start], pre).ratio() if pre else 1.0
    b = difflib.SequenceMatcher(None, text[end:end + len(suf)], suf).ratio() if suf else 1.0
    return a + b


def anchor(text: str, p: dict) -> dict:
    """Where a passage is in this text: {"status": "ok"|"changed"|"missing", "start", "end", "found"}.
    An exact quote that occurs more than once is told apart by its prefix and suffix."""
    q = p.get("quote", "")
    if not q:
        return {"status": "missing"}
    hits = [m.start() for m in re.finditer(re.escape(q), text)]
    if hits:
        s = max(hits, key=lambda h: _context_score(text, h, h + len(q), p))
        return {"status": "ok", "start": s, "end": s + len(q), "found": q}
    # Not verbatim: seed at the longest common block, then try windows of about the quote's length around it,
    # snapped to word boundaries, and keep the most similar one.
    sm = difflib.SequenceMatcher(None, text, q, autojunk=False)
    m = sm.find_longest_match(0, len(text), 0, len(q))
    if m.size < 8:
        return {"status": "missing"}
    origin = m.a - m.b
    best = (0.0, 0, 0)
    starts = {max(0, origin + d) for d in range(-CONTEXT, CONTEXT + 1, 4)}
    for s in starts:
        s = _snap_back(text, s)
        for length in (int(len(q) * f) for f in (0.85, 0.95, 1.0, 1.05, 1.15, 1.3)):
            e = _snap_forward(text, min(len(text), s + length))
            r = difflib.SequenceMatcher(None, text[s:e], q, autojunk=False).ratio()
            if r > best[0]:
                best = (r, s, e)
    r, s, e = best
    if r >= FUZZY:
        return {"status": "changed", "start": s, "end": e, "found": text[s:e], "similarity": round(r, 3)}
    return {"status": "missing", "similarity": round(r, 3)}


def _snap_back(text: str, i: int) -> int:
    while 0 < i < len(text) and not text[i - 1].isspace():
        i -= 1
    return i


def _snap_forward(text: str, i: int) -> int:
    while i < len(text) and not text[i].isspace():  # to the end of the word
        i += 1
    return i


def fragment_url(url: str, quote: str) -> str:
    """The document URL with a text fragment (#:~:text=start,end) that scrolls to and highlights the quote in
    browsers that support it. Long quotes use their first and last words."""
    if not url or not quote.strip():
        return url
    words = quote.split()
    if len(words) > 1 and re.fullmatch(r"\(?[0-9a-z]{1,4}[.)]", words[0]):
        words = words[1:]  # a paragraph or point number ("12.", "(a)") is often a separate element on the page
    enc = lambda s: urlquote(s, safe="").replace("-", "%2D")
    frag = enc(" ".join(words)) if len(words) <= 8 else f"{enc(' '.join(words[:4]))},{enc(' '.join(words[-4:]))}"
    return f"{url.split('#')[0]}#:~:text={frag}"
