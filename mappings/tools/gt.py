"""Shared helpers for the ground-truth mapping file (mappings/ground_truth.json)."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GROUND_TRUTH = ROOT / "mappings" / "ground_truth.json"
ORDA_TERMS = ROOT / "mappings" / "orda_terms.json"
FORM_HANDLER = ROOT / "idat" / "dsa40_form_handler"
VLOPSE_FIXTURES = FORM_HANDLER / "fixtures" / "vlopses"
VLOPSE_QUESTION_FIXTURES = FORM_HANDLER / "fixtures" / "vlopse_questions"
OPERATOR_PY = FORM_HANDLER / "validation" / "operator.py"
DSA_SEED = FORM_HANDLER / "migrations" / "data" / "0002_initial_data_dsa_questions.json"
# idat's icons: only names in idat/assets/icons/allowlist.json exist, their shapes are built
# into idat/core/icons/icons.json by `npm run build:icons` (the SVG files are gone)
ICONS_JSON = ROOT / "idat" / "core" / "icons" / "icons.json"

# The categories are the editor's groups (wizard sections): data["categories"], in wizard
# order. These are the defaults a file without groups starts from: idat's QuestionCategory
# values before the groups became editable. A group's "legacy" lists the old keys it
# replaces, so workbook re-imports and idat's data migration can map them.
CATEGORIES = [
    "general", "contact_details", "collaboration", "qualifications", "affiliation",
    "funding_commercial_interests", "research_project", "technical", "requested_data",
    "previous_experience", "data_security", "legal",
]
CATEGORY_LABELS = {
    "general": "General", "contact_details": "Researcher", "collaboration": "Collaboration",
    "qualifications": "Qualifications", "affiliation": "Affiliation",
    "funding_commercial_interests": "Funding / Commercial Interests",
    "research_project": "Research Project", "technical": "Technical",
    "requested_data": "Requested Data", "previous_experience": "Previous Experience",
    "data_security": "Data Security", "legal": "Legal",
}
CATEGORY_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
# Legal category: what a platform question asks people to agree to, and the documents it refers to.
CONSENT_KINDS = ["declaration", "agreement", "acknowledgement", "consent", "commitment", "certification", "marketing"]
# law: the DSA, the delegated act, the GDPR; reference: analyses and model agreements (AWO), not platform documents
DOCUMENT_KINDS = ["terms", "policy", "privacy", "agreement", "certification", "documentation", "pricing", "law",
                  "reference", "other"]
DOCUMENT_STATUSES = ["found", "unconfirmed", "not-found"]
# European Commission documents (tools/ec_documents.py): decisions, press releases … of DSA enforcement
EC_DOCUMENT_KINDS = ["decision", "press-release", "summary", "annex", "commitments", "statement", "other"]
EC_DOCUMENT_STATUSES = ["listed", "no-longer-listed"]

# Help content (help panel, IDAT-help-cards-proposal.md): cards in this order.
CARD_TONES = ["requirement", "pitfall", "tip", "community"]
# Validation rules: on a platform question ("constraints", what the platform's form
# enforces) and on a MAIN question ("validation", IDAT's own rule for the answer).
CONSTRAINT_INTS = ["min_chars", "max_chars", "min_words", "max_words", "max_mb", "max_files",
                   "max_months", "min_items", "max_items"]
CONSTRAINT_FORMATS = ["", "email", "url", "https", "orcid", "phone"]
# Width of a MAIN question on its page: a 6-column grid, filled row by row in wizard order
# (full = 6, half = 3, third = 2 columns). Absent = full; on small screens every question is full width.
WIDTHS = {"full": 6, "half": 3, "third": 2}

# Profile fields: what the researcher keeps in their account, so idat can prefill MAIN answers
# (MAIN question "prefill": "<scope>.<key>") and the researcher can skip those questions.
# Edited in the editor's Profile view and stored in data["profile_fields"]; these defaults (from the
# Figma profile screens 09.1 and 09.2) apply to a file without them. "profile" = the researcher's
# account; "affiliation" = the affiliation selected for the application, the primary one by default.
# "in_idat": idat's models have the field today; otherwise it needs a model field first.
# The personal e-mail is left out: the profile promises it is never sent to platforms.
# "same_as": "<scope>.<key>" makes a field fall back to that field of the researcher's PRIMARY
# affiliation (their main institution) unless they specify otherwise; fields with the same
# "same_as_toggle" share one "Same as institution" switch in the profile (on by default, Figma
# 09.1/09.1b). Used for the researcher's location: platforms ask where the researcher is based,
# which is where their institution is unless they say otherwise.
# "organisation" = the institution of the selected affiliation: one record shared by every account
# affiliated with it (ROR id where there is one); an affiliation is user x organisation plus the
# user's own position, unit and verified e-mail there.
PREFILL_SCOPES = {"profile": "Researcher profile", "affiliation": "Selected affiliation (primary by default)",
                  "organisation": "Organisation of the selected affiliation (shared)"}
PROFILE_FIELD_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
DEFAULT_PROFILE_FIELDS = [
    {"scope": "profile", "key": "first_name", "label": "First name", "input_type": "text", "in_idat": True, "note": "User.first_name"},
    {"scope": "profile", "key": "last_name", "label": "Last name", "input_type": "text", "in_idat": True, "note": "User.last_name"},
    {"scope": "profile", "key": "email", "label": "Sign-in e-mail (institutional)", "input_type": "text", "in_idat": True, "note": "User.email"},
    {"scope": "profile", "key": "orcid", "label": "ORCID iD", "input_type": "text", "in_idat": True, "note": "User.orcid"},
    {"scope": "organisation", "key": "name", "label": "Organisation", "input_type": "text", "in_idat": False, "note": "Figma 09.2"},
    {"scope": "affiliation", "key": "position", "label": "Position (e.g. Postdoctoral researcher)", "input_type": "text", "in_idat": False, "note": "Figma 09.2"},
    {"scope": "affiliation", "key": "unit", "label": "Department or unit", "input_type": "text", "in_idat": False, "note": "Figma 09.2"},
    {"scope": "affiliation", "key": "email", "label": "Institutional e-mail (verified)", "input_type": "text", "in_idat": False, "note": "Figma 09.2"},
    {"scope": "organisation", "key": "country", "label": "Country of the organisation", "input_type": "iso-3166-1", "in_idat": False, "note": "Figma 09.2"},
    {"scope": "organisation", "key": "state", "label": "State or province of the organisation", "input_type": "text", "in_idat": False, "note": "Figma 09.2"},
    {"scope": "organisation", "key": "city", "label": "City of the organisation", "input_type": "text", "in_idat": False, "note": "Figma 09.2"},
    {"scope": "profile", "key": "country", "label": "Your country", "input_type": "iso-3166-1", "in_idat": False, "note": "Figma 09.1b",
     "same_as": "organisation.country", "same_as_toggle": "location"},
    {"scope": "profile", "key": "state", "label": "Your state or province", "input_type": "text", "in_idat": False, "note": "Figma 09.1b",
     "same_as": "organisation.state", "same_as_toggle": "location"},
    {"scope": "profile", "key": "city", "label": "Your city", "input_type": "text", "in_idat": False, "note": "Figma 09.1b",
     "same_as": "organisation.city", "same_as_toggle": "location"},
]


def idat_icons() -> dict[str, dict]:
    """idat's icons by name: {"body", "viewBox", "filled"}; {} without icons.json."""
    if not ICONS_JSON.is_file():
        return {}
    return json.loads(ICONS_JSON.read_text(encoding="utf-8"))["icons"]


def icon_svg(name: str) -> bytes | None:
    """A standalone SVG of idat's icon <name> (as <c-icon> draws it: Lucide stroked at
    1.75, logos filled), or None for a name idat doesn't have."""
    icon = idat_icons().get(name)
    if icon is None:
        return None
    paint = ('fill="currentColor" stroke="none"' if icon["filled"] else
             'fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"')
    # Lucide bodies set stroke-width="2" on their <g>: <c-icon> overrides it with CSS (icon-stroke)
    body = icon["body"].replace('stroke-width="2"', 'stroke-width="1.75"')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{icon["viewBox"]}" {paint}>'
            f"{body}</svg>").encode()


def profile_fields(data: dict) -> list[dict]:
    """The profile and affiliation fields, as edited (data["profile_fields"]) or the defaults."""
    return data.get("profile_fields") if isinstance(data.get("profile_fields"), list) else DEFAULT_PROFILE_FIELDS


def profile_field_ids(data: dict) -> set[str]:
    return {f"{f.get('scope')}.{f.get('key')}" for f in profile_fields(data)}


def category_keys(data: dict) -> list[str]:
    """Group keys in wizard order; the defaults for a file without groups."""
    return [c["key"] for c in data.get("categories", []) if c.get("key")] or list(CATEGORIES)


def category_labels(data: dict) -> dict[str, str]:
    """Labels as set in the editor (data["categories"]), else the defaults above."""
    own = {c.get("key"): c.get("label") for c in data.get("categories", []) if c.get("label")}
    return {k: own.get(k) or CATEGORY_LABELS.get(k, k) for k in category_keys(data)}


def category_help(data: dict) -> dict[str, str]:
    """What belongs in each group (an editor note)."""
    return {c.get("key"): c.get("description", "") for c in data.get("categories", []) if c.get("description")}


# Groups ("categories") sort questions in the editor. The wizard's flow is separate: data["flow"]
# is the sections of its "Enter details" step in order (the sidebar), each {"key", "label", "icon",
# "description", "tips", "cards", "pages": [{"title", "description", "questions": [{"key", "width"}]}]},
# with MAIN questions from any group. A MAIN question is on at most one page. (idat's wizard "steps"
# are Choose platforms, Enter details, Review, Generate, Submit.)
# Platform question keys are the platform's prefix and the question's position (AE1, AE2 …). Questions added in
# the editor ("origin": "editor") renumber the ones below; a workbook question whose key changed keeps its key in
# the workbook as "workbook_key", so a re-import (import_workbook.py --merge) still matches it.
PLATFORM_KEY_RE = re.compile(r"^([A-Za-z]+)(\d+)$")


def platform_key_prefix(p: dict) -> str:
    for q in p.get("questions", []):
        m = PLATFORM_KEY_RE.match(q.get("key", ""))
        if m:
            return m.group(1)
    return (p.get("slug") or "Q")[:2].upper()


def update_limit_refs(data: dict, slug: str, mapping: dict[str, str]) -> None:
    """Follow renamed platform question keys in the limit cards drafted from them ("from_limits": "<slug>:<key>",
    the key in the card's footer) and in the rejected drafts."""
    if not mapping:
        return
    prefix = f"{slug}:"
    for m in data.get("main_questions", []):
        for c in m.get("cards", []):
            ref = c.get("from_limits") or ""
            if ref.startswith(prefix):
                c["from_limits"] = prefix + mapping.get(ref[len(prefix):], ref[len(prefix):])
                c["footer"] = re.sub(r"\(([A-Za-z]+\d+)\)", lambda x: f"({mapping.get(x.group(1), x.group(1))})", c.get("footer", ""))
        if m.get("limit_cards_rejected"):
            m["limit_cards_rejected"] = [prefix + mapping.get(r[len(prefix):], r[len(prefix):]) if r.startswith(prefix) else r
                                         for r in m["limit_cards_rejected"]]


# Providers and services: a form ("platforms" entry) can cover several designated platforms ("services",
# each {"key", "name", "option"}) of one "provider". With a "service_question" every selected service is its
# own application on the form, with that question answered by the service's "option"; without, one
# application covers all selected services. A platform question's "services" limits it to some (absent = all).
def services(p: dict) -> list[dict]:
    return p.get("services") or [{"key": p["slug"], "name": p["name"], "option": ""}]


def provider(p: dict) -> str:
    return p.get("provider") or p["name"]


def asked_for(q: dict, service_key: str) -> bool:
    return "services" not in q or service_key in q["services"]


def validate_platform_meta(data: dict, errors: list[str]) -> None:
    """platform_type, logo and modality must be values idat accepts (a Vlopse with an unknown logo breaks
    every page showing it)."""
    known_icons = idat_icons()
    for p in data.get("platforms", []):
        for where, x in [(p.get("name"), p), *((f"{p.get('name')} › {s.get('name')}", s) for s in p.get("services") or [])]:
            if x.get("platform_type") and x["platform_type"] not in PLATFORM_TYPES:
                errors.append(f"{where}: platform type {x['platform_type']!r} is not one of {sorted(PLATFORM_TYPES)}")
            if x.get("logo") and known_icons and x["logo"] not in known_icons:
                errors.append(f"{where}: logo {x['logo']!r} is not in idat/assets/icons/allowlist.json")
        if p.get("modality") and p["modality"] not in MODALITIES:
            errors.append(f"{p.get('name')}: modality {p['modality']!r} is not one of {sorted(MODALITIES)}")


def validate_services(data: dict, errors: list[str]) -> None:
    seen: dict[str, str] = {}
    for p in data.get("platforms", []):
        own = set()
        for s in p.get("services") or []:
            k = s.get("key", "")
            if not CATEGORY_KEY_RE.match(k.replace("-", "_")):
                errors.append(f"{p.get('name')}: service key {k!r} must be lowercase letters, digits and hyphens")
            if k in seen:
                errors.append(f"{p.get('name')}: service {k!r} is also a service of {seen[k]}")
            seen[k] = p.get("name")
            own.add(k)
            if not (s.get("name") or "").strip():
                errors.append(f"{p.get('name')}: service {k!r} has no name")
        sq = p.get("service_question")
        if sq:
            q = next((x for x in p.get("questions", []) if x.get("key") == sq), None)
            if q is None:
                errors.append(f"{p.get('name')}: service question {sq!r} is not one of its questions")
            else:
                for s in p.get("services") or []:
                    if s.get("option") not in q.get("options", []):
                        errors.append(f"{p.get('name')}: service {s.get('key')!r}: {s.get('option')!r} is not an option of {sq}")
        for q in p.get("questions", []):
            if "services" in q and set(q["services"]) - own:
                errors.append(f"{p.get('name')} {q.get('key')}: asked for unknown services {sorted(set(q['services']) - own)}")


# Display conditions of a platform question ("conditions", all must hold): {"question_id", "operator", "value"}.
# The value is a string, a list of strings for in/not_in and "" for answered/empty. contains/not_contains test one
# option of a multi-select answer. Keep in step with the editor (COND_OPS) and idat's schema.py (Operator).
CONDITION_OPS = ("eq", "neq", "in", "not_in", "contains", "not_contains", "answered", "empty")
CONDITION_LIST_OPS = ("in", "not_in")
CONDITION_NO_VALUE_OPS = ("answered", "empty")

CONDITION_RE = re.compile(r"^\(?\s*([A-Za-z]+\d+[a-z]?)\s*(==|!=)\s*(.+?)\s*\)?$")
CONDITION_INCLUDES_RE = re.compile(
    r"^\(?\s*([A-Za-z]+\d+[a-z]?)\s+(does not include|doesn't include|includes|contains)\s+(.+?)\s*\)?$", re.IGNORECASE)
CONDITION_ANSWERED_RE = re.compile(r"^\(?\s*([A-Za-z]+\d+[a-z]?)\s+is\s+(not\s+)?(answered|empty)\s*\)?$", re.IGNORECASE)


def _unquote(value: str) -> str:
    return value.strip().strip("'\"").strip()


def parse_condition_part(part: str) -> dict | None:
    """One part of a form's condition: "<key> ==|!= <value>" (eq/neq; values separated by ";" give in/not_in),
    "<key> includes <value>" (contains/not_contains) or "<key> is [not] answered|empty"; None if it is none."""
    part = part.strip()
    if m := CONDITION_INCLUDES_RE.match(part):
        negated = "not" in m.group(2).lower() or "n't" in m.group(2).lower()
        return {"question_id": m.group(1), "operator": "not_contains" if negated else "contains", "value": _unquote(m.group(3))}
    if m := CONDITION_ANSWERED_RE.match(part):
        answered = (m.group(3).lower() == "answered") != bool(m.group(2))
        return {"question_id": m.group(1), "operator": "answered" if answered else "empty", "value": ""}
    if m := CONDITION_RE.match(part):
        values = [v for v in (_unquote(x) for x in m.group(3).split(";")) if v]
        if len(values) > 1:
            return {"question_id": m.group(1), "operator": "in" if m.group(2) == "==" else "not_in", "value": values}
        return {"question_id": m.group(1), "operator": "eq" if m.group(2) == "==" else "neq", "value": _unquote(m.group(3))}
    return None


def condition_problem(c: dict) -> str | None:
    """Why a structured condition is malformed, or None."""
    op, value = c.get("operator"), c.get("value")
    if op not in CONDITION_OPS:
        return f"condition operator must be one of {', '.join(CONDITION_OPS)}, not {op!r}"
    if op in CONDITION_LIST_OPS:
        if not isinstance(value, list) or not value or not all(isinstance(v, str) and v for v in value):
            return f"condition {op} needs a non-empty list of values"
    elif op in CONDITION_NO_VALUE_OPS:
        if value not in ("", None):
            return f"condition {op} takes no value"
    elif not isinstance(value, str):
        return f"condition {op} needs one value"
    return None


def parse_condition(raw: str, service_q: str | None) -> tuple[list[dict], bool]:
    """Structured conditions (AND) without the parts on the service question; ok=False if a part is not one
    parse_condition_part understands (or an OR)."""
    text = re.sub(r"^\s*if\s+", "", raw or "", flags=re.IGNORECASE).strip()
    if not text:
        return [], True
    out, ok = [], True
    for part in re.split(r"\s+AND\s+", text):
        if service_q and re.search(rf"\b{re.escape(service_q)}\b", part):
            continue  # decided by the platform the application is for
        c = None if " OR " in part else parse_condition_part(part)
        if c is None:
            ok = False
            continue
        out.append(c)
    return out, ok


# Lists: a MAIN question with input_type "list" is answered with one entry per collaborator, funding source …
# Its "card" is laid out like a wizard page and asked once per entry (Figma 03.7 "Form / Item Block"):
#   {"name_from": [item keys], "noun": "researcher", "add_label": "Add researcher", "description", "min", "max",
#    "questions": [{"key", "width"}]}
# Each entry is a fold headed by its number and its name, the answers of "name_from" joined ("2 Jonas Berg");
# "noun" words the count and remove texts ("3 of 9 researchers", "Remove this researcher").
# The card's questions are the list's ITEMS: ordinary MAIN questions, asked only inside the card. "like" on
# an item names the question about the applicant it mirrors (collab-email like email-inst): for a linked idat
# user ("link_people" on the list) the item is filled the way that question is prefilled for the applicant.
# "link_by" on such a list names the item whose answer finds a registered idat user (collab-email: the verified
# institutional e-mail); the card asks it first, so the rest can be filled from the account.
# A platform question mapped to a list has "list": {"key", "items": [item keys] | null (not decided yet),
#   "mode": "joined" (one field, entries joined) | "per-item" (the form repeats it per entry), "min", "max"}.
LIST_MODES = ["joined", "per-item"]
CARD_TEXTS = ("noun", "description", "add_label")
OLD_LIST_KEYS = ("items",)  # MAIN
OLD_LIST_Q_KEYS = ("fields", "per_item", "max_items", "fields_suggested")  # platform question


def is_list(m: dict | None) -> bool:
    return bool(m) and m.get("input_type") == "list"


def list_items(m: dict | None) -> list[str]:
    """The item keys of a list, in the card's order ([] for anything else)."""
    return [q.get("key") for q in ((m or {}).get("card") or {}).get("questions") or [] if isinstance(q, dict)]


def item_of(data: dict) -> dict[str, str]:
    """item key -> its list's key"""
    return {k: m["key"] for m in data.get("main_questions", []) for k in list_items(m)}


def like_chain(data: dict, key: str) -> list[str]:
    """[item, like question, profile field] as far as it resolves, e.g. collab-email, email-inst, profile.email_inst."""
    mains = mains_by_key(data)
    m = mains.get(key) or {}
    out = [key]
    like = mains.get(m.get("like") or "")
    if like:
        out.append(like["key"])
        if like.get("prefill"):
            out.append(like["prefill"])
    return out


def _count(v, lo: int) -> bool:
    return v is None or (isinstance(v, int) and not isinstance(v, bool) and v >= lo)


def validate_items(data: dict, errors: list[str]) -> None:
    mains = {m.get("key"): m for m in data.get("main_questions", [])}
    seen: dict[str, str] = {}
    for m in data.get("main_questions", []):
        key = m.get("key")
        if any(k in m for k in OLD_LIST_KEYS):
            errors.append(f"MAIN {key!r}: \"items\" is a card now; run tools/lists_v2.py")
        if m.get("fields"):
            errors.append(f"MAIN {key!r}: attributes (fields) are item or narrower questions now; run tools/item_questions.py")
        if m.get("link_people") is not None and (not is_list(m) or not isinstance(m["link_people"], bool)):
            errors.append(f"MAIN {key!r}: link_people is true/false, and only on a list")
        if m.get("link_by") is not None:
            if not m.get("link_people"):
                errors.append(f"MAIN {key!r}: link_by needs link_people")
            elif m["link_by"] not in list_items(m):
                errors.append(f"MAIN {key!r}: link_by {m['link_by']!r} is no item of the card")
        if m.get("like"):
            if m["like"] not in mains or m["like"] == key:
                errors.append(f"MAIN {key!r}: like {m['like']!r} is no other MAIN question")
            elif is_list(mains[m["like"]]):
                errors.append(f"MAIN {key!r}: like {m['like']!r} is a list")
        card = m.get("card")
        if card is None:
            if is_list(m):
                errors.append(f"MAIN {key!r}: a list needs a card")
            continue
        if not is_list(m):
            errors.append(f"MAIN {key!r}: a card only goes on a list (input_type \"list\")")
        if not isinstance(card, dict) or not isinstance(card.get("questions"), list):
            errors.append(f"MAIN {key!r}: card must be {{\"questions\": [{{\"key\", \"width\"}}], …}}")
            continue
        for t in CARD_TEXTS:
            if not isinstance(card.get(t, ""), str):
                errors.append(f"MAIN {key!r}: card {t} must be text")
        if not _count(card.get("min"), 0) or not _count(card.get("max"), 1):
            errors.append(f"MAIN {key!r}: card min/max must be whole numbers (min >= 0, max >= 1)")
        elif card.get("min") is not None and card.get("max") is not None and card["min"] > card["max"]:
            errors.append(f"MAIN {key!r}: card min is above max")
        if "title" in card:
            errors.append(f"MAIN {key!r}: card title is name_from now; run tools/lists_v2.py")
        nf = card.get("name_from", [])
        if not isinstance(nf, list) or any(k not in list_items(m) for k in nf):
            errors.append(f"MAIN {key!r}: card name_from must list items of the card")
        for e in card["questions"]:
            k = e.get("key") if isinstance(e, dict) else None
            if not k:
                errors.append(f"MAIN {key!r}: card question without key")
                continue
            if e.get("width", "full") not in WIDTHS:
                errors.append(f"MAIN {key!r}: item {k!r} has unknown width {e.get('width')!r}")
            if k not in mains:
                errors.append(f"MAIN {key!r}: item {k!r} is no MAIN question")
            elif k == key or is_list(mains[k]):
                errors.append(f"MAIN {key!r}: item {k!r} cannot be the list itself or another list")
            elif k in seen:
                errors.append(f"MAIN {k!r}: item of both {seen[k]!r} and {key!r}")
            seen[k] = key
    for p in data.get("platforms", []):
        for q in p.get("questions", []):
            where = f"{p.get('name')} {q.get('key')}"
            if any(k in q for k in OLD_LIST_Q_KEYS):
                errors.append(f"{where}: fields/per_item/max_items are \"list\" now; run tools/lists_v2.py")
            lq = q.get("list")
            if lq is None:
                continue
            if not isinstance(lq, dict):
                errors.append(f"{where}: list must be {{\"key\", \"items\", \"mode\", \"min\", \"max\"}}")
                continue
            lst = mains.get(lq.get("key"))
            if not is_list(lst):
                errors.append(f"{where}: {lq.get('key')!r} is no list")
                continue
            if lq["key"] not in q.get("src", []):
                errors.append(f"{where}: list {lq['key']!r} is not a MAIN source")
            items = list_items(lst)
            if lq.get("items") is not None:
                if not isinstance(lq["items"], list):
                    errors.append(f"{where}: list items must be a list of item keys, or null (not decided)")
                else:
                    for k in lq["items"]:
                        if k not in items:
                            errors.append(f"{where}: {k!r} is no item of {lq['key']!r}")
            if lq.get("mode", "joined") not in LIST_MODES:
                errors.append(f"{where}: list mode must be one of {LIST_MODES}")
            if not _count(lq.get("min"), 0) or not _count(lq.get("max"), 1):
                errors.append(f"{where}: list min/max must be whole numbers (min >= 0, max >= 1)")
            elif lq.get("min") is not None and lq.get("max") is not None and lq["min"] > lq["max"]:
                errors.append(f"{where}: list min is above max")


def flow(data: dict) -> list[dict]:
    return data.get("flow") or []


def flow_layout(data: dict) -> list[dict]:
    """The sections with their pages, each question {"key", "width"} (width defaults to full)."""
    return [{**{k: v for k, v in st.items() if k != "pages"},
             "pages": [{"title": pg.get("title", ""), "description": pg.get("description", ""),
                        "questions": [{"key": q["key"], "width": q.get("width") if q.get("width") in WIDTHS else "full"}
                                      for q in pg.get("questions", [])]}
                       for pg in st.get("pages") or [{"title": "", "questions": []}]]}
            for st in flow(data)]


def flow_order(data: dict) -> dict[str, int]:
    """MAIN key -> position in the wizard (questions not in the flow are missing)."""
    keys = [q["key"] for st in flow(data) for pg in st.get("pages", []) for q in pg.get("questions", [])]
    return {k: i for i, k in enumerate(dict.fromkeys(keys))}


def legacy_categories(data: dict) -> dict[str, str]:
    """Old category key -> current group key (a group's own key maps to itself)."""
    out = {}
    for c in data.get("categories", []):
        for old in c.get("legacy", []):
            out[old] = c["key"]
    for k in category_keys(data):
        out[k] = k
    return out


def all_doc_ids(data: dict) -> set[str]:
    return {d.get("id") for d in [*data.get("legal_documents", []), *data.get("ec_documents", [])]}


def passage_ids(data: dict) -> set[str]:
    """Every "<document id>#<passage id>" a help tip or card can cite."""
    return {f"{d.get('id')}#{p.get('id')}" for d in data.get("legal_documents", []) for p in d.get("passages", [])}


def mains_by_key(data: dict) -> dict:
    return {m.get("key"): m for m in data.get("main_questions", [])}


def validate_passages(where: str, doc: dict, main_keys: set[str], errors: list[str]) -> None:
    """legal_documents[].passages: highlighted clauses (tools/passages.py)."""
    from passages import ISSUES, RATINGS  # tools/ is on the path wherever gt is imported
    seen: set[str] = set()
    for p in doc.get("passages", []):
        pid = p.get("id")
        if not pid or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", pid) or pid in seen:
            errors.append(f"{where}: passage id missing, malformed or duplicated ({pid!r})")
        seen.add(pid)
        if not (p.get("quote") or "").strip():
            errors.append(f"{where}: passage {pid!r} has no quote")
        if p.get("issue") and p["issue"] not in ISSUES:
            errors.append(f"{where}: passage {pid!r} has unknown issue {p['issue']!r}")
        if p.get("rating") and p["rating"] not in RATINGS:
            errors.append(f"{where}: passage {pid!r} has unknown rating {p['rating']!r} (within, beyond, unclear)")
        for k in p.get("relevant_to", []):
            if k not in main_keys:
                errors.append(f"{where}: passage {pid!r} is relevant to unknown MAIN question {k!r}")


def validate_help(where: str, obj: dict, slugs: set[str], errors: list[str], docs: set[str] | None = None,
                  passages: set[str] | None = None) -> None:
    ids: set[str] = set()
    for x in [*obj.get("tips", []), *obj.get("cards", [])]:
        # "passage": "<document id>#<passage id>", a highlighted clause the tip or card rests on
        if x.get("passage") and passages is not None and x["passage"] not in passages:
            errors.append(f"{where}: help {'tip' if 'title' in x else 'card'} cites unknown passage {x['passage']!r}")
    for x in [*obj.get("tips", []), *obj.get("cards", [])]:
        # "doc": a legal_documents or ec_documents id the tip or card cites (its URL and title are the source)
        if x.get("doc") and docs is not None and x["doc"] not in docs:
            errors.append(f"{where}: help {'tip' if 'title' in x else 'card'} cites unknown document {x['doc']!r}")
    for t in obj.get("tips", []):
        if not t.get("id") or t["id"] in ids:
            errors.append(f"{where}: help tip id missing or duplicated ({t.get('id')!r})")
        ids.add(t.get("id"))
        if not (t.get("title") or "").strip():
            errors.append(f"{where}: help tip {t.get('id')!r} has no title")
    for c in obj.get("cards", []):
        if c.get("tone") not in CARD_TONES:
            errors.append(f"{where}: help card with unknown tone {c.get('tone')!r}")
        if c.get("platform") and c["platform"] not in slugs:
            errors.append(f"{where}: help card for unknown platform {c['platform']!r}")
        if c.get("sample") not in (None, "") and (not isinstance(c["sample"], int) or c["sample"] < 0):
            errors.append(f"{where}: help card sample must be a whole number")


def validate_constraints(where: str, rules: dict | None, errors: list[str]) -> None:
    if not rules:
        return
    for k, v in rules.items():
        if k in CONSTRAINT_INTS:
            if not isinstance(v, int) or v < 0:
                errors.append(f"{where}: {k} must be a whole number")
        elif k == "format":
            if v not in CONSTRAINT_FORMATS:
                errors.append(f"{where}: unknown format {v!r}")
        elif k == "file_types":
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                errors.append(f"{where}: file_types must be a list of extensions")
        elif k != "note":
            errors.append(f"{where}: unknown rule {k!r}")
    for lo, hi in (("min_chars", "max_chars"), ("min_words", "max_words"), ("min_items", "max_items")):
        if isinstance(rules.get(lo), int) and isinstance(rules.get(hi), int) and rules[lo] > rules[hi]:
            errors.append(f"{where}: {lo} is larger than {hi}")


# amount: a number (idat's AmountField, e.g. funding-amount); its currency is a question of its own
INPUT_TYPES = ["text", "file_upload", "date_select", "selection", "multi_select", "iso-3166-1", "list", "amount"]
# "list": a MAIN question answered with one entry per collaborator, funding source …; its "card" holds the
# item questions (see list_items). idat has no repeating input type yet: the seed exports it as "text".
# on-platform: the researcher answers this on the platform's own form (a consent or agreement idat can't give for
# them); idat explains what it means instead of collecting it (export: legal.json "handover", no mapping)
RESOLUTIONS = ["mapped", "platform-specific", "not-needed", "open", "on-platform"]
RELATIONS = ["same", "coarser", "finer"]
ROUTES = ["art40-12", "art40-4"]
# idat's Vlopse metadata (idat/vlopse/models.py). A platform entry (one form = one Vlopse) has "operator" (legal
# entity), "platform_type" (group in idat's platform picker) and "logo" (a name in idat's icon allowlist, "" = its
# first letter); a service of a form can set its own platform_type and logo. "meta_suggested": true = drafted by
# tools/platform_meta.py, still to check. "modality": how one applies, Vlopse.ApplicationModality ("" = unknown).
PLATFORM_TYPES = {"social_media": "Social media & video", "search_engine": "Search engines",
                  "marketplace": "Marketplaces", "app_store": "App stores", "maps_travel": "Maps & travel",
                  "knowledge": "Knowledge", "adult": "Adult content", "other": "Other"}
MODALITIES = {"unknown": "Unknown", "form": "Web form", "email": "E-mail", "icpsr": "ICPSR portal"}
GRANULARITIES = ["general", "platform-specific"]
ORDA_MATCHES = ["exact", "close", "broader", "narrower", "related", "none"]


def parse_path(path: str) -> list[tuple[str, bool]]:
    """'orda:madeBy/^orda:hasApplication' -> [('orda:madeBy', False), ('orda:hasApplication', True)].

    The SPARQL property-path subset used for ORDA alignments: steps joined by '/',
    a leading '^' marks an inverse step.
    """
    steps = []
    for raw in (path or "").split("/"):
        raw = raw.strip()
        if raw:
            steps.append((raw.lstrip("^").strip(), raw.startswith("^")))
    return steps


def implemented_operations() -> list[str]:
    """Operation keys handled by hydrate_operator() in validation/operator.py."""
    if not OPERATOR_PY.exists():
        return []
    return re.findall(r'case\s+"([\w-]+)"', OPERATOR_PY.read_text(encoding="utf-8"))


def load(path: Path = GROUND_TRUTH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump(data: dict, path: Path = GROUND_TRUTH) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    Path(path).write_text(text, encoding="utf-8")


# "options_from": "platform" on a MAIN question: the platforms offer different choices (accmod). idat asks it once per
# selected platform (granularity platform-specific) with the type and options of that platform's question.
OPTIONS_FROM = ("platform",)


def option_sources(data: dict, key: str) -> list[tuple[dict, dict]]:
    """(platform, question) of the Art. 40(12) forms mapped to MAIN `key`."""
    return [(p, q) for p in data.get("platforms", []) if p.get("route", "art40-12") == "art40-12"
            for q in p.get("questions", []) if q.get("resolution") == "mapped" and key in q.get("src", [])]


def main_options(data: dict, m: dict) -> list[str]:
    """The options a condition on MAIN question m can test: its own, or with options_from "platform" those of
    its platform questions."""
    if m.get("options_from") != "platform":
        return list(m.get("options", []))
    out: list[str] = []
    for _, q in option_sources(data, m.get("key")):
        out += [o for o in q.get("options", []) if o not in out]
    return out


def show_conditions(rule) -> list[dict] | None:
    """The conditions of a show_when rule, {"question", "values"} each: one condition, or
    {"all": [...]} (AND) / {"any": [...]} (OR). None if the rule is malformed."""
    if isinstance(rule, dict) and len(rule) == 1 and ("all" in rule or "any" in rule):
        conds = next(iter(rule.values()))
    else:
        conds = [rule]
    ok = isinstance(conds, list) and conds and all(
        isinstance(c, dict) and set(c) == {"question", "values"} and isinstance(c["question"], str)
        and isinstance(c["values"], list) and c["values"] and all(isinstance(v, str) for v in c["values"])
        for c in conds)
    return conds if ok else None


def show_loops(key: str, mains: dict) -> bool:
    """Whether MAIN question `key` depends on itself through show_when conditions."""
    pending, seen = [key], set()
    while pending:
        rule = (mains.get(pending.pop()) or {}).get("show_when")
        for c in show_conditions(rule) or [] if rule else []:
            if c["question"] == key:
                return True
            if c["question"] not in seen:
                seen.add(c["question"])
                pending.append(c["question"])
    return False


def validate(data: dict) -> list[str]:
    """Structural errors that make the file unusable for export. Empty list = valid.

    Softer findings (open questions, unimplemented operations, missing ORDA terms …)
    are shown in the editor's Issues view instead.
    """
    errors: list[str] = []
    seen_cat: set[str] = set()
    labels_seen: dict[str, str] = {}
    slugs_all = {p.get("slug") for p in data.get("platforms", [])}
    legacy_seen: dict[str, str] = {}
    for c in data.get("categories", []):
        k = c.get("key")
        if not k or not CATEGORY_KEY_RE.match(k):
            errors.append(f"group {k!r}: key must be lowercase letters, digits and underscores")
        for old in c.get("legacy", []):
            if old in legacy_seen and legacy_seen[old] != k:
                errors.append(f"group {k!r}: old key {old!r} is also claimed by {legacy_seen[old]!r}")
            legacy_seen[old] = k
        for gone in ("pages", "icon", "tips", "cards"):
            if c.get(gone):
                errors.append(f"group {k!r}: {gone} belong to a wizard section now (flow); run tools/split_flow.py")
        if k in seen_cat:
            errors.append(f"category {k!r}: listed twice")
        seen_cat.add(k)
        label = (c.get("label") or "").strip()
        if not label:
            errors.append(f"category {k!r}: label is empty")
        elif label.lower() in labels_seen:
            errors.append(f"category {k!r}: label {label!r} is also used by {labels_seen[label.lower()]!r}")
        else:
            labels_seen[label.lower()] = k
    doc_ids: set[str] = set()
    for doc in data.get("legal_documents", []):
        i = doc.get("id", "")
        if not i or i in doc_ids:
            errors.append(f"legal document {i!r}: id missing or duplicated")
        doc_ids.add(i)
        if doc.get("kind") not in DOCUMENT_KINDS:
            errors.append(f"legal document {i!r}: unknown kind {doc.get('kind')!r}")
        if doc.get("status") not in DOCUMENT_STATUSES:
            errors.append(f"legal document {i!r}: unknown status {doc.get('status')!r}")
        urls = doc.get("urls", [])
        if not isinstance(urls, list) or not all(isinstance(u, str) and u for u in urls):
            errors.append(f"legal document {i!r}: urls must be a list of URLs")
        validate_passages(f"legal document {i!r}", doc, set(mains_by_key(data)), errors)
        validate_help(f"legal document {i!r}", doc, slugs_all, errors, all_doc_ids(data), passage_ids(data))
        rv = doc.get("reviewed")  # the version (text hash) last read for the analysis and the help (editor: Legal)
        if rv is not None and not (isinstance(rv, dict) and re.fullmatch(r"[0-9a-f]{64}", rv.get("sha256") or "")
                                   and re.fullmatch(r"\d{4}-\d{2}-\d{2}", rv.get("date") or "")):
            errors.append(f"legal document {i!r}: reviewed needs sha256 and date (YYYY-MM-DD)")
    ec_ids: set[str] = set()
    for doc in data.get("ec_documents", []):
        i = doc.get("id", "")
        if not i or i in ec_ids or i in doc_ids:
            errors.append(f"Commission document {i!r}: id missing or duplicated")
        ec_ids.add(i)
        if doc.get("kind") not in EC_DOCUMENT_KINDS:
            errors.append(f"Commission document {i!r}: unknown kind {doc.get('kind')!r}")
        if doc.get("status") not in EC_DOCUMENT_STATUSES:
            errors.append(f"Commission document {i!r}: unknown status {doc.get('status')!r}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", doc.get("date") or ""):
            errors.append(f"Commission document {i!r}: date must be YYYY-MM-DD")
    for p in data.get("platforms", []):
        rv = p.get("live_reviewed")  # the formwatch capture the mapping was last checked against (editor: Live forms)
        if rv is not None and not (isinstance(rv, dict) and re.fullmatch(r"[0-9a-f]{64}", rv.get("sha") or "")
                                   and re.fullmatch(r"\d{4}-\d{2}-\d{2}", rv.get("date") or "")):
            errors.append(f"{p.get('name')}: live_reviewed needs sha (SHA-256 of the capture) and date (YYYY-MM-DD)")
        live_seen: dict[str, str] = {}
        for q in p.get("questions", []):
            lk = q.get("live_key")
            if lk is not None:
                if not isinstance(lk, str) or not lk:
                    errors.append(f"{p.get('name')} {q.get('key')}: live_key must be a non-empty string")
                elif lk in live_seen:
                    errors.append(f"{p.get('name')} {q.get('key')}: live_key {lk!r} is also linked to {live_seen[lk]}")
                else:
                    live_seen[lk] = q.get("key")
            for c in q.get("consents", []):
                where = f"{p.get('name')} {q.get('key')}"
                if c.get("kind") not in CONSENT_KINDS:
                    errors.append(f"{where}: unknown consent kind {c.get('kind')!r}")
                for ref in c.get("docs", []):
                    if ref not in doc_ids:
                        errors.append(f"{where}: consent refers to unknown legal document {ref!r}")
                for ref in c.get("passages", []):  # the clauses this item actually agrees to ("<doc>#<passage>")
                    if ref not in passage_ids(data):
                        errors.append(f"{where}: consent refers to unknown passage {ref!r}")
    cats = set(category_keys(data))
    ops = {o.get("key") for o in data.get("operations", [])}
    for o in data.get("operations", []):
        names = [i.get("key", "") for i in o.get("inputs", [])]
        if "" in names or len(names) != len(set(names)):
            errors.append(f"operation {o.get('key')!r}: input names must be set and unique")
        for sl in o.get("platforms", []):
            if sl not in slugs_all:
                errors.append(f"operation {o.get('key')!r}: unknown platform {sl!r}")
    seen_pf: set[str] = set()
    for f in profile_fields(data):
        fid = f"{f.get('scope')}.{f.get('key')}"
        if f.get("scope") not in PREFILL_SCOPES:
            errors.append(f"profile field {fid!r}: unknown scope {f.get('scope')!r}")
        if not PROFILE_FIELD_KEY_RE.match(f.get("key") or ""):
            errors.append(f"profile field {fid!r}: key must be lowercase letters, digits and underscores")
        if fid in seen_pf:
            errors.append(f"profile field {fid!r}: listed twice")
        seen_pf.add(fid)
        if not (f.get("label") or "").strip():
            errors.append(f"profile field {fid!r}: label is empty")
        if f.get("input_type") not in INPUT_TYPES:
            errors.append(f"profile field {fid!r}: unknown input type {f.get('input_type')!r}")
    by_id = {f"{f.get('scope')}.{f.get('key')}": f for f in profile_fields(data)}
    for fid, f in by_id.items():
        if not f.get("same_as"):
            if f.get("same_as_toggle"):
                errors.append(f"profile field {fid!r}: same_as_toggle without same_as")
            continue
        target = by_id.get(f["same_as"])
        if f.get("scope") != "profile":
            errors.append(f"profile field {fid!r}: only researcher profile fields can be 'same as' an affiliation field")
        elif target is None or target.get("scope") not in ("affiliation", "organisation"):
            errors.append(f"profile field {fid!r}: same_as {f['same_as']!r} is no affiliation or organisation field")
        elif target.get("input_type") != f.get("input_type"):
            errors.append(f"profile field {fid!r}: input type differs from its same_as field {f['same_as']!r}")
        if not PROFILE_FIELD_KEY_RE.match(f.get("same_as_toggle") or ""):
            errors.append(f"profile field {fid!r}: same_as_toggle must be lowercase letters, digits and underscores")
    main_keys: set[str] = set()
    for m in data.get("main_questions", []):
        key = m.get("key", "")
        if not key:
            errors.append("MAIN question without key")
        elif key in main_keys:
            errors.append(f"duplicate MAIN key {key!r}")
        main_keys.add(key)
        if m.get("category") not in cats:
            errors.append(f"MAIN {key!r}: unknown group {m.get('category')!r}")
        if m.get("prefill") and m["prefill"] not in profile_field_ids(data):
            errors.append(f"MAIN {key!r}: prefill from {m['prefill']!r}, which is no profile field")
        validate_help(f"MAIN {key!r}", m, slugs_all, errors, all_doc_ids(data), passage_ids(data))
        validate_constraints(f"MAIN {key!r} validation", m.get("validation"), errors)
        if m.get("input_type") not in INPUT_TYPES:
            errors.append(f"MAIN {key!r}: unknown input type {m.get('input_type')!r}")
        if "options_from" in m:
            if m["options_from"] not in OPTIONS_FROM:
                errors.append(f"MAIN {key!r}: options_from must be one of {', '.join(OPTIONS_FROM)}")
            elif m.get("granularity") != "platform-specific":
                errors.append(f"MAIN {key!r}: options_from \"platform\" needs platform-specific answers")
    mains = {m.get("key"): m for m in data.get("main_questions", [])}
    for m in data.get("main_questions", []):
        key, rule = m.get("key"), m.get("show_when")
        if "other" in m:
            errors.append(f"MAIN {key!r}: \"other\" is replaced by show_when on the text question (tools/show_when.py)")
        if rule is None:
            continue
        conds = show_conditions(rule)
        if conds is None:
            errors.append(f"MAIN {key!r}: show_when must be {{\"question\": MAIN key, \"values\": [option, …]}} "
                          f"or {{\"all\" | \"any\": [those]}}")
            continue
        for c in conds:
            ctrl = mains.get(c["question"])
            if ctrl is None or ctrl is m:
                errors.append(f"MAIN {key!r}: show_when refers to {c['question']!r}, which is no other MAIN question")
                continue
            missing = [v for v in c["values"] if v not in main_options(data, ctrl)]
            if missing:
                errors.append(f"MAIN {key!r}: show_when values {missing} are not options of {c['question']!r}")
        if show_loops(key, mains):
            errors.append(f"MAIN {key!r}: show_when loops (it depends on itself)")
    for m in data.get("main_questions", []):
        if not isinstance(m.get("when_hidden", ""), str):
            errors.append(f"MAIN {m.get('key')!r}: when_hidden must be text")
    for p in data.get("platforms", []):
        for q in p.get("questions", []):
            wh = q.get("when_hidden")
            if wh is None:
                continue
            if not isinstance(wh, dict) or not all(isinstance(v, str) for v in wh.values()):
                errors.append(f"{p.get('name')} {q.get('key')}: when_hidden must be {{MAIN key: text}}")
            elif set(wh) - set(q.get("src", [])):
                errors.append(f"{p.get('name')} {q.get('key')}: when_hidden for {sorted(set(wh) - set(q.get('src', [])))}, "
                              f"which are not its MAIN sources")
    for p in data.get("platforms", []):
        for q in p.get("questions", []):
            where = f"{p.get('name')} {q.get('key')}"
            vm = q.get("value_map")
            # map-options: our option -> the platform's; "*" is the fallback, "" drops an item
            if vm is not None and not (isinstance(vm, dict) and all(
                    isinstance(k, str) and isinstance(v, str) for k, v in vm.items())):
                errors.append(f"{where}: value_map must be {{our option: the platform's}}")
            if not isinstance(q.get("value", ""), str):
                errors.append(f"{where}: value must be text")
    checklist_ids = {i["id"] for c in data.get("checklists", []) for i in c.get("items", [])}
    for key, m in mains.items():
        parent, seen = m.get("parent") or "", {key}
        if parent and parent not in mains:
            errors.append(f"MAIN {key!r}: unknown parent {parent!r}")
        while parent and parent in mains:
            if parent in seen:
                errors.append(f"MAIN {key!r}: parent chain loops back ({parent!r})")
                break
            seen.add(parent)
            parent = mains[parent].get("parent") or ""
        for ref in m.get("checklist", []):
            if ref not in checklist_ids:
                errors.append(f"MAIN {key!r}: unknown checklist item {ref!r}")
        fkeys: set[str] = set()
        for fld in m.get("fields", []):
            fk = fld.get("key", "")
            if not fk:
                errors.append(f"MAIN {key!r}: field without key")
            elif fk in fkeys:
                errors.append(f"MAIN {key!r}: duplicate field {fk!r}")
            fkeys.add(fk)
            if fld.get("like") and fld["like"] not in mains:
                errors.append(f"MAIN {key!r} field {fk!r}: unknown MAIN key {fld['like']!r} in 'like'")
    slugs: set[str] = set()
    for p in data.get("platforms", []):
        slug = p.get("slug", "")
        if slug in slugs:
            errors.append(f"duplicate platform slug {slug!r}")
        slugs.add(slug)
        qkeys: set[str] = set()
        for q in p.get("questions", []):
            qk = q.get("key", "")
            where = f"{p.get('name')} {qk}"
            if q.get("origin") == "editor" and not (q.get("text") or "").strip():
                errors.append(f"{p.get('name')} {qk}: added question without text")
            if not qk:
                errors.append(f"{p.get('name')}: question without key")
            elif qk in qkeys:
                errors.append(f"{where}: duplicate question key")
            qkeys.add(qk)
            if q.get("category") not in cats:
                errors.append(f"{where}: unknown group {q.get('category')!r}")
            validate_constraints(f"{where} constraints", q.get("constraints"), errors)
            res = q.get("resolution")
            if res not in RESOLUTIONS:
                errors.append(f"{where}: unknown resolution {res!r}")
            # an operation may produce the answer without MAIN sources; otherwise optional
            # questions may stay unanswered: the export skips them with a warning
            if (res == "mapped" and not q.get("src") and not q.get("operation")
                    and q.get("required") is not False):
                errors.append(f"{where}: resolution 'mapped' without MAIN source")
            for s in q.get("src", []):
                if s not in main_keys:
                    errors.append(f"{where}: unknown MAIN key {s!r}")
            op = q.get("operation")
            if op and op not in ops:
                errors.append(f"{where}: unknown operation {op!r}")
        for q in p.get("questions", []):
            for c in q.get("conditions", []):
                if c.get("question_id") not in qkeys:
                    errors.append(
                        f"{p.get('name')} {q.get('key')}: condition references "
                        f"unknown question {c.get('question_id')!r}"
                    )
                if problem := condition_problem(c):
                    errors.append(f"{p.get('name')} {q.get('key')}: {problem}")
    validate_services(data, errors)
    validate_platform_meta(data, errors)
    validate_items(data, errors)
    validate_flow(data, slugs_all, errors)
    return errors


def validate_flow(data: dict, slugs: set[str], errors: list[str]) -> None:
    mains = {m.get("key") for m in data.get("main_questions", [])}
    items = item_of(data)
    step_keys: set[str] = set()
    placed: dict[str, str] = {}
    for st in flow(data):
        k = st.get("key")
        where = f"wizard section {k!r}"
        if not k or not CATEGORY_KEY_RE.match(k):
            errors.append(f"{where}: key must be lowercase letters, digits and underscores")
        if k in step_keys:
            errors.append(f"{where}: listed twice")
        step_keys.add(k)
        if not (st.get("label") or "").strip():
            errors.append(f"{where}: label is empty")
        validate_help(where, st, slugs, errors, all_doc_ids(data), passage_ids(data))
        pages = st.get("pages")
        if not isinstance(pages, list) or not pages:
            errors.append(f"{where}: needs at least one page")
            continue
        for n, pg in enumerate(pages, 1):
            for q in pg.get("questions", []):
                qk = q.get("key")
                if qk not in mains:
                    errors.append(f"{where} page {n}: unknown MAIN question {qk!r}")
                elif qk in items:
                    errors.append(f"{where} page {n}: {qk!r} is an item of {items[qk]!r}: it is asked in that list's block")
                elif qk in placed:
                    errors.append(f"{where} page {n}: {qk!r} is already on {placed[qk]}")
                placed.setdefault(qk, f"{where} page {n}")
                if "width" in q and q["width"] not in WIDTHS:
                    errors.append(f"{where} page {n}: {qk!r} width {q['width']!r} is not one of {', '.join(WIDTHS)}")
