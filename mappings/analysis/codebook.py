"""Coding of platform form questions against Art. 40(12) DSA and Art. 40(8)(b)-(e).

Level A (legal status) comes from a frozen table: a default per MAIN group plus
exceptions by MAIN key, and a few codes per platform question. It is frozen here,
not read from the editor's groups, so that moving a question in the wizard never
changes the analysis.

Level B (how a requirement is measured) is derived from the platform question:
input type, options, required, conditions, limits.

Standard library only; the notebook (art40-12-forms.ipynb) does the charts.
"""

import collections
import json
import re
from pathlib import Path

GROUND_TRUTH = Path(__file__).resolve().parent.parent / "ground_truth.json"
PORTAL = "dsa-access-portal"

# ---------------------------------------------------------------- codebook

REQUIRED = {
    "purpose": "Systemic-risk purpose",
    "b-independence": "(b) Independence",
    "c-funding": "(c) Funding disclosed",
    "d-security": "(d) Security & data protection",
    "e-necessity": "(e) Necessity & proportionality",
    "e-contribution": "(e) Contribution of results",
}
REQUIRED_LONG = {
    "purpose": "Research on systemic risks in the Union (Art. 40(12), 34(1))",
    "b-independence": "Independence from commercial interests (Art. 40(8)(b))",
    "c-funding": "Funding of the research disclosed (Art. 40(8)(c))",
    "d-security": "Data security, confidentiality, personal data (Art. 40(8)(d))",
    "e-necessity": "Data and time frames necessary and proportionate (Art. 40(8)(e))",
    "e-contribution": "Expected results contribute to the purposes (Art. 40(8)(e))",
}
PROCEDURAL = {"proc": "Procedural"}
BEYOND = {
    "x-affiliation": "Affiliation",
    "x-qualification": "Qualifications & track record",
    "x-design": "Research design review",
    "x-ethics": "Ethics approval",
    "x-publication": "Publication plans",
    "x-technical": "Audit of the researcher's client",
}
BEYOND_LONG = {
    "x-affiliation": "Affiliation with an organisation (Art. 40(8)(a), not referred to by 40(12))",
    "x-qualification": "CV, endorsement, publications, discipline, earlier scraping",
    "x-design": "Method, literature review, citations",
    "x-ethics": "Evidence of ethics approval",
    "x-publication": "Plans or dates for publication (Art. 40(8)(g), not referred to by 40(12))",
    "x-technical": "Compliance review of the researcher's API client",
}
LEGAL = {"legal": "Terms & consents"}
STATUS = {"required": REQUIRED, "procedural": PROCEDURAL, "beyond": BEYOND, "legal": LEGAL}

GROUP_DEFAULT = {
    "contact_details": "proc",
    "collaboration": "proc",
    "qualifications": "x-qualification",
    "affiliation": "x-affiliation",
    "funding_commercial_interests": "c-funding",
    "research_project": "purpose",
    "technical": "proc",
    "requested_data": "e-necessity",
    "previous_experience": "x-qualification",
    "data_security": "d-security",
    "legal": "legal",
    "general": "proc",
}

# MAIN key -> (code, contested): contested codes are for the second coder
EXCEPTIONS = {
    # contact details
    "discipline": ("x-qualification", True),
    "discipline-other": ("x-qualification", True),
    "orcid": ("proc", True),
    # collaboration: onward sharing is a confidentiality question
    "collab-share-binary": ("d-security", False),
    "collab-share": ("d-security", False),
    "collab-share-datause": ("d-security", False),
    # funding group: commercial-* is (b), funding-* is (c)
    "commercial-purpose-binary": ("b-independence", False),
    "commercial-purpose-text": ("b-independence", False),
    "commercial-purpose-evidence": ("b-independence", False),
    "commercial-purpose-evidence-type": ("b-independence", False),
    "commercial-interests-binary": ("b-independence", False),
    "commercial-interests-text": ("b-independence", False),
    # research project
    "research-title": ("proc", False),
    "research-keywords": ("proc", True),
    "research-role": ("proc", False),
    "research-start": ("proc", True),
    "research-end": ("proc", True),
    "research-timeline": ("proc", True),
    "research-outcomes": ("e-contribution", False),
    "research-method": ("x-design", True),
    "research-summary-litreview": ("x-design", False),
    "research-citations": ("x-design", False),
    "research-ethics": ("x-ethics", False),
    "research-publication": ("x-publication", False),
    "research-publication-binary": ("x-publication", False),
    "research-publication-date": ("x-publication", False),
    "data-combination-binary": ("d-security", True),
    # technical
    "data-acc-start": ("e-necessity", False),
    "data-acc-end": ("e-necessity", False),
    "data-refresh": ("e-necessity", True),
    "data-commercialised": ("b-independence", False),
    "accmod-scraping-prev": ("x-qualification", True),
    "tech-client-availability": ("x-technical", False),
    "tech-client-link": ("x-technical", False),
    "tech-client-demo-info": ("x-technical", False),
    "tech-client-evidence": ("x-technical", False),
    "tech-client-crossplatform-binary": ("x-technical", False),
    "tech-client-projects-binary": ("x-technical", False),
    "tech-client-demo-consent": ("legal", False),
    # requested data
    "data-requested-U18": ("d-security", True),
    "data-personal": ("d-security", False),
    "data-grounds": ("d-security", False),
    "data-combination": ("d-security", True),
    # previous experience: asking about earlier applications is logistics
    "prev-application": ("proc", True),
    "prev-application-text": ("proc", True),
    # general
    "confirmation-4012": ("purpose", False),
}

# platform questions without MAIN sources
DIRECT = {
    ("google", "G1"): "proc",
    ("google", "G2"): "proc",
    ("youtube", "Y1"): "proc",
    ("google", "G46"): "proc",
    ("google", "G46a"): "proc",
}

# codes a platform question carries on top of its MAIN sources (its wording asks more)
EXTRA = {
    ("tiktok", "T16"): {"b-independence"},  # "must be independent from commercial interests ... disclose funding"
}

MODES = ["declaration", "choice", "narrative", "link", "date", "document"]
MODE_LABEL = {
    "declaration": "Self-declaration",
    "choice": "Structured choice",
    "narrative": "Narrative",
    "link": "Link",
    "date": "Date",
    "document": "Document",
}

AFFILIATION_TOPICS = {"org-type", "org-affil-binary", "independent-research", "org-name"}

# ---------------------------------------------------------------- coding

_YESNO = re.compile(r"^(yes|no|i agree|agree|true|false|i confirm)\b", re.I)


def load(path=GROUND_TRUTH):
    return json.loads(Path(path).read_text())


def main_code(m):
    if m["key"] in EXCEPTIONS:
        return EXCEPTIONS[m["key"]][0]
    return GROUP_DEFAULT[m["category"]]


def topics(q):
    out = list(q["src"])
    for items in (q.get("fields") or {}).values():
        out += items
    return out


def mode(q, mains):
    """How the platform measures the answer."""
    t = q["input_type"]
    if t == "file_upload":
        return "document"
    if t == "date_select":
        return "date"
    if t in ("selection", "multi_select"):
        opts = q["options"]
        if len(opts) <= 1 or all(_YESNO.match(o.strip()) for o in opts):
            return "declaration"
        return "choice"
    fmt = (q.get("constraints") or {}).get("format") or ""
    srcfmt = {((mains.get(s) or {}).get("validation") or {}).get("format") for s in q["src"]}
    if fmt in ("url", "https") or (q["src"] and srcfmt <= {"url", "https"}):
        return "link"
    if len(q["src"]) == 1 and re.search(r"\b(link|url)\b", q["text"], re.I):
        return "link"
    return "narrative"


def codes_of(slug, q, mains):
    if (slug, q["key"]) in DIRECT:
        return {DIRECT[(slug, q["key"])]}
    base = {main_code(mains[k]) for k in topics(q) if k in mains}
    return base | EXTRA.get((slug, q["key"]), set())


def status_of(code):
    for status, codes in STATUS.items():
        if code in codes:
            return status
    raise KeyError(code)


def code(gt):
    """One row per platform question (not-needed ones left out)."""
    mains = {m["key"]: m for m in gt["main_questions"]}
    rows = []
    for p in gt["platforms"]:
        for q in p["questions"]:
            if q["resolution"] == "not-needed":
                continue
            conditional = bool(q["conditions"] or q["condition_raw"])
            rows.append({
                "platform": p["slug"],
                "name": p["name"],
                "route": "art40-4" if p["slug"] == PORTAL else "art40-12",
                "email": p.get("modality") == "email",
                "key": q["key"],
                "text": q["text"],
                "codes": sorted(codes_of(p["slug"], q, mains)),
                "topics": topics(q),
                "required": q["required"],  # None on e-mail applications
                "conditional": conditional,
                "floor": bool(q["required"]) and not conditional,
                "mode": mode(q, mains),
                "relation": q["relation"],
                "max_chars": (q.get("constraints") or {}).get("max_chars"),
                "options": q["options"],
                "consents": [c["kind"] for c in q.get("consents", [])],
            })
    return rows


def affiliation_verdict(rows):
    """Per platform: is affiliation a de facto condition?

    mandatory = an organisation name is required and always shown;
    branch    = the form lets you say you're not affiliated.
    """
    out = {}
    for slug in dict.fromkeys(r["platform"] for r in rows):
        rs = [r for r in rows if r["platform"] == slug and set(r["topics"]) & AFFILIATION_TOPICS]
        if not rs:
            out[slug] = ("not asked", [])
            continue
        branch = any(set(r["topics"]) & {"org-affil-binary", "independent-research"} for r in rs)
        hard = any(r["floor"] and "org-name" in r["topics"] for r in rs)
        if hard:
            v = "mandatory, contradicting its own branch" if branch else "mandatory"
        elif branch:
            v = "optional (branch)"
        elif rs[0]["email"]:
            v = "asked (e-mail)"
        else:
            v = "optional"
        out[slug] = (v, rs)
    return out


def contested():
    return [k for k, (_, c) in EXCEPTIONS.items() if c]


def uncoded(rows):
    return [f'{r["platform"]}:{r["key"]}' for r in rows if not r["codes"]]


def coverage(rows, slug, code_):
    """'floor' if every applicant answers it, 'asked' if only optional or conditional, None if not asked."""
    rs = [r for r in rows if r["platform"] == slug and code_ in r["codes"]]
    if not rs:
        return None, rs
    return ("floor" if any(r["floor"] for r in rs) else "asked"), rs


if __name__ == "__main__":
    rows = code(load())
    c = collections.Counter(code_ for r in rows for code_ in r["codes"])
    print(len(rows), "questions;", dict(c))
    print("uncoded:", uncoded(rows))
