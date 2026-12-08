#!/usr/bin/env python3
"""Export mappings/ground_truth.json into idat's formats (and the ORDA alignment).

    python3 mappings/tools/export_idat.py              # -> mappings/export/
    python3 mappings/tools/export_idat.py --install    # also overwrite idat's fixtures (then: manage.py load_questions, load_mappings)
    python3 mappings/tools/export_idat.py --art40-12-only --out mappings/export-art40-12
                                                       # Art. 40(12) platforms only, without ORDA

--art40-12-only leaves out the Art. 40(4) DSA Data Access Portal (its seed file, the MAIN
questions only it asks, checklist links and "route" fields) and the ORDA alignment (orda/).

Writes to the output directory:
  vlopses/<slug>.json                       VLOPSEConfiguration {mappings, conditions}; a
                                            mapping may carry "when_hidden" {MAIN key: text}
                                            (format of idat/dsa40_form_handler/fixtures/vlopses)
  seed/0002_initial_data_dsa_questions.json MAIN questions in the 0002 data-migration format;
                                            a question asked only while others have given
                                            values carries "show_when": {question, values}
                                            or {all | any: [those]}, and "when_hidden": text
                                            (loaded by migration 0004)
  seed/0003_initial_data_vlopse_questions/<Name>.json
                                            platform questions in the 0003 data-migration format
  orda/main_orda_alignment.ttl              MAIN questions as SHACL property shapes on
                                            orda:DataAccessApplication, aligned to ORDA
  orda/orda_gaps.md                         MAIN questions without an ORDA term / proposed terms
  granularity.json                          MAIN hierarchy (parent/children), checklist links and
                                            which platform question asks each MAIN question, at
                                            which granularity; for lists (e.g. collab-list) their
                                            "card" (laid out like a page) and "items" (MAIN questions
                                            asked once per entry), "item_of" and "like" on each item,
                                            and per platform question "list" (items it needs, null =
                                            not decided; mode joined/per-item; min/max), plus the
                                            older "fields", "max_items" and "per_item"
  categories.json                           the groups (the editor's grouping; DSAQuestion.category):
                                            key, label, description, old keys ("legacy")
  providers.json                            providers and their designated platforms (Google:
                                            Maps, Play, Search, Shopping, YouTube; Meta:
                                            Facebook, Instagram), each with its form and whether
                                            it is its own application on it ("per-service")
  forms/<slug>-questions.csv                questions of a form that covers several platforms
                                            (Google, Meta), with an x per platform asked for
  vlopses/services/<key>.json               per service of a form with a service question
                                            (Google G1): the questions asked for it, with
                                            "fixed": {G1: "Maps"}
  flow.json                                 the wizard's sections in order (Enter details sidebar):
                                            key, label, icon, description and "pages" (title,
                                            description), each with its MAIN questions in
                                            order as {key, width}
                                            (full | half | third of a 6-column grid, filled
                                            row by row); questions from any group
  help.json                                 help-panel content per wizard section and per MAIN question:
                                            helper line, tips (accordion) and cards (help card),
                                            including the cards drafted from form limits
                                            and help on legal documents, with the full detail
                                            (card kinds, platform, footer; "body" in help markup)
  seed/wizard_infos.json                    the same help as idat WizardInfo records (dsa40_wizard,
                                            shown with <c-help.insight-card> / <c-help.accordion>):
                                            presentation, tone, order, title, plain-text body and
                                            targets by key (sections, dsa_questions); see README
  seed/vlopses.json                         idat's platforms (Vlopse): one per Art. 40(12) form, in the
                                            format of vlopse/migrations/data/0002_initial_data.json plus
                                            operator, platform_type and logo
  validation.json                           IDAT's validation rule per MAIN question and the
                                            limits of each platform question
  profile.json                              the researcher-profile and affiliation fields and
                                            the MAIN questions each one prefills
  legal.json                                legal documents and, per legal platform question,
                                            what it asks people to agree to
  report.md                                 warnings and differences to the current idat fixtures

Only questions with resolution "mapped" become mappings. Conditions are keyed by
MAIN key, as idat's condition service expects.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402
import passages as passages_mod  # noqa: E402

DEFAULT_OUT = gt.ROOT / "mappings" / "export"
SEED_0003 = gt.FORM_HANDLER / "migrations" / "data" / "0003_initial_data_vlopse_questions"
QUESTION_BASE = "https://w3id.org/orda/idat/question/"  # placeholder namespace, see README

WB_TYPES = {
    "text": "free form", "selection": "selection", "multi_select": "multi-select",
    "file_upload": "file upload", "date_select": "date-select", "iso-3166-1": "selection",
}
CATEGORY_LABELS = dict(gt.CATEGORY_LABELS)  # replaced by the labels set in the editor in main()
MAINS: dict[str, dict] = {}  # MAIN questions by key, filled in main() (options_from in platform_config)
IMPLEMENTED: set[str] = set(gt.implemented_operations())  # idat's operations (validation/operator.py)
KEY_RE = re.compile(r"^[A-Za-z][\w-]*$")
SKOS = {"exact": "skos:exactMatch", "close": "skos:closeMatch", "broader": "skos:broadMatch",
        "narrower": "skos:narrowMatch", "related": "skos:relatedMatch"}


FUNDING_BY_TYPE = {"GOOGLE-gov-funding", "GOOGLE-priv-funding"}


def type_translation(platform: dict) -> dict:
    """The value_map of the form's map-options question on funding-type, or {}."""
    for q in platform["questions"]:
        if q.get("operation") == "map-options" and "funding-type" in q["src"] and q.get("value_map"):
            return dict(q["value_map"])
    return {}


def platform_config(platform: dict, warn: list[str]) -> dict:
    mappings: dict = {}
    conditions: dict[str, list] = {}
    for q in platform["questions"]:
        if q["resolution"] != "mapped":
            continue
        src, op = q["src"], q.get("operation")
        where = f"{platform['name']} {q['key']}"
        if not src and not op:
            warn.append(f"{where}: optional, mapped without MAIN source or operation; skipped")
            continue
        if len(src) > 1 and not op:
            warn.append(f"{where}: {len(src)} MAIN sources but no operation; skipped")
            continue
        # idat's load_mappings rejects an operation it doesn't implement, or one
        # without what it needs: leave the question out instead of the whole platform
        if op and op not in IMPLEMENTED:
            warn.append(f"{where}: operation {op!r} not implemented in idat; skipped")
            continue
        value_map = {k: v for k, v in (q.get("value_map") or {}).items()}
        if op in FUNDING_BY_TYPE:
            # government / private funders: by the form's own translation of the funding types
            # (Google G23), so the two questions can't disagree
            value_map = type_translation(platform)
            if not value_map:
                warn.append(f"{where}: {op} needs the form's map-options question on funding-type; skipped")
                continue
        value = (q.get("value") or "").strip()
        if op == "map-options" and not value_map:
            warn.append(f"{where}: map-options without a value_map; skipped")
            continue
        if op == "set-value" and not value:
            warn.append(f"{where}: set-value without a value; skipped")
            continue
        # what this question receives for a source its show_when rule hid (overrides the MAIN default)
        hidden = {k: v for k, v in (q.get("when_hidden") or {}).items() if k in src and v}
        per_item = (q.get("list") or {}).get("mode") == "per-item"
        # a source whose options come from each form (options_from "platform", e.g. accmod): idat builds this
        # platform's field from the question's own type and options
        own_options = len(src) == 1 and not op and platform.get("route", "art40-12") == "art40-12" \
            and (MAINS.get(src[0]) or {}).get("options_from") == "platform"
        if op or hidden or per_item or own_options:
            entry = {"src": src[0] if len(src) == 1 else src} if src else {"src": []}
            if per_item:
                entry["per_item"] = True  # the form asks this once per item of the source's list
            if op:
                entry["operation"] = op
            if hidden:
                entry["when_hidden"] = hidden
            if op == "map-options" or op in FUNDING_BY_TYPE:
                entry["value_map"] = value_map
            # the entry questions it takes from a list source (G44: names, G45: emails)
            if op and (q.get("list") or {}).get("items"):
                entry["item_fields"] = list(q["list"]["items"])
            if op == "set-value":
                entry["value"] = value
            if own_options:
                entry["input_type"] = q["input_type"]
                if q.get("options"):
                    entry["options"] = q["options"]
            mappings[q["key"]] = entry
        else:
            mappings[q["key"]] = src[0]
        # a condition only on the form's service question is decided per platform ("Asked for")
        if q.get("condition_raw") and not q.get("conditions") and not gt.parse_condition(q["condition_raw"], platform.get("service_question")) == ([], True):
            warn.append(f"{where}: condition {q['condition_raw']!r} not structured; not exported")
        for main_key in src:
            bucket = conditions.setdefault(main_key, [])
            for c in q.get("conditions", []):
                c = {"question_id": c["question_id"], "operator": c["operator"], "value": c.get("value") or ""}
                if c not in bucket:
                    bucket.append(c)
    return {"mappings": mappings, "conditions": {k: v for k, v in conditions.items() if v}}


def service_config(platform: dict, svc: dict, warn: list[str]) -> dict:
    """The application for one service of a form with a service question (Google Maps on Google's form): the
    questions asked for that service, the service question fixed to the service's option ("fixed": idat has
    no operator for a constant yet) and no conditions on the service question (they are decided)."""
    sq = platform["service_question"]
    sub = {**platform, "questions": [q for q in platform["questions"]
                                     if gt.asked_for(q, svc["key"]) and q["key"] != sq]}
    config = platform_config(sub, [])
    config["conditions"] = {k: [c for c in v if c["question_id"] != sq] for k, v in config["conditions"].items()}
    config["conditions"] = {k: v for k, v in config["conditions"].items() if v}
    return {"service": svc["key"], "form": platform["slug"], "fixed": {sq: svc["option"]}, **config}


def form_questions_csv(path: Path, platform: dict) -> None:
    """The questions of a form that covers several platforms, one row each, with an x per platform it is asked
    for. Questions asked for none of the form's platforms (Google's YouTube questions) are left out."""
    svcs = gt.services(platform)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Key", "Question", "Type", "Required", "Options", "Details",
                    *(s["name"] for s in svcs), "Form condition", "Resolution", "MAIN questions", "Operation", "Note"])
        for q in platform["questions"]:
            if not any(gt.asked_for(q, s["key"]) for s in svcs):
                continue
            fixed = q["key"] == platform.get("service_question")
            w.writerow([q["key"], q["text"], q.get("type_raw") or q["input_type"],
                        {True: "yes", False: "no"}.get(q.get("required"), ""), " | ".join(q.get("options", [])),
                        q.get("details", ""),
                        *(("= " + s["option"]) if fixed else ("x" if gt.asked_for(q, s["key"]) else "") for s in svcs),
                        q.get("condition_raw", ""), q["resolution"], ", ".join(q["src"]), q.get("operation") or "",
                        q.get("note", "")])


def providers_export(data: dict) -> list[dict]:
    """The providers and their designated platforms (what researchers choose in idat), each with the form it
    is applied for on. "application": "per-service" = one application per selected service on that form
    (the form's service question is fixed, see vlopses/services/<key>.json); "shared" = one application on
    the form covers all of the provider's selected services on it."""
    out: dict[str, dict] = {}
    for p in data["platforms"]:
        if p.get("route", "art40-12") != "art40-12":
            continue
        entry = out.setdefault(gt.provider(p), {"provider": gt.provider(p), "platforms": []})
        for svc in gt.services(p):
            entry["platforms"].append({
                "key": svc["key"], "name": svc["name"], "form": p["slug"],
                "application": "per-service" if p.get("service_question") else "shared",
                **({"fixed": {p["service_question"]: svc["option"]}} if p.get("service_question") else {}),
                "questions": sum(1 for q in p["questions"] if gt.asked_for(q, svc["key"])),
                # idat's picker group and logo for this service; a service without its own takes the form's
                "platform_type": svc.get("platform_type") or p.get("platform_type") or "other",
                "logo": svc.get("logo", p.get("logo", "")) or "",
            })
    return list(out.values())


VLOPSE_SEED = gt.ROOT / "idat" / "vlopse" / "migrations" / "data" / "0002_initial_data.json"
VLOPSE_SEED_FIELDS = ["name", "operator", "platform_type", "logo", "platform_information", "account_required",
                      "application_link", "modality"]


def vlopse_seed(data: dict, warn: list[str]) -> tuple[list[dict], list[str]]:
    """The Art. 40(12) forms as idat's platform seed (format of idat/vlopse/migrations/data/0002_initial_data.json:
    one Vlopse per form, booleans as "True"/"False"), plus the Vlopse fields of migration 0003 (operator,
    platform_type, logo). A form idat already has keeps idat's name, which identifies it there (X.com → X).
    Returns the seed and the report lines comparing it with idat's."""
    current = json.loads(VLOPSE_SEED.read_text(encoding="utf-8")) if VLOPSE_SEED.is_file() else []
    seed, lines, matched = [], [], set()
    for p in data["platforms"]:
        if p.get("route", "art40-12") != "art40-12":
            continue
        names = {p["name"].lower(), (p.get("idat_fixture") or "").lower()}
        theirs = next((e for e in current if e["name"].lower() in names), None)
        entry = {
            "name": theirs["name"] if theirs else p["name"],
            "operator": p.get("operator", ""),
            "platform_type": p.get("platform_type") or "other",
            "logo": p.get("logo", ""),
            "platform_information": p.get("info_url", ""),
            "account_required": "True" if p.get("account_required") else "False",
            "application_link": p.get("form_url", ""),
            "modality": p.get("modality") or "unknown",
        }
        seed.append(entry)
        link = entry["application_link"]
        if entry["modality"] == "icpsr" and "icpsr" not in link:
            warn.append(f"{p['name']}: modality is icpsr, but the application link is not ICPSR's portal: {link}")
        if entry["modality"] == "email" and link and "@" not in link:
            warn.append(f"{p['name']}: modality is email, but the application link is no e-mail address: {link}")
        if p.get("meta_suggested"):
            warn.append(f"{p['name']}: platform details are suggestions (tools/platform_meta.py), not checked yet")
        if theirs is None:
            lines.append(f"- {entry['name']}: new in idat")
            continue
        matched.add(theirs["name"])
        changed = [f"{f} {theirs.get(f, '')!r} → {entry[f]!r}" for f in ("platform_information", "account_required",
                   "application_link", "modality") if str(theirs.get(f, "")) != entry[f]]
        if changed:
            lines.append(f"- {entry['name']}: " + "; ".join(changed))
    lines += [f"- {e['name']}: only in idat (not exported; delete it there or add the form here)"
              for e in current if e["name"] not in matched]
    return seed, lines


def granularity(data: dict) -> dict:
    """MAIN hierarchy plus who asks what, at which granularity (Art. 40(12) platforms)."""
    children: dict[str, list[str]] = {}
    for m in data["main_questions"]:
        if m.get("parent"):
            children.setdefault(m["parent"], []).append(m["key"])
    asked: dict[str, list[dict]] = {}
    for p in data["platforms"]:
        for q in p["questions"]:
            if q["resolution"] == "mapped":
                for s in q["src"]:
                    entry = {"platform": p["slug"], "route": p.get("route", "art40-12"),
                             "question": q["key"], "relation": q.get("relation", "same")}
                    lq = q.get("list") or {}
                    if lq.get("key") == s:
                        entry["list"] = {k: lq.get(k) for k in ("items", "mode", "min", "max")}
                        # the keys idat's earlier readers know
                        if lq.get("items") is not None:
                            entry["fields"] = lq["items"]
                        if lq.get("max"):
                            entry["max_items"] = lq["max"]
                        if lq.get("mode") == "per-item":
                            entry["per_item"] = True
                    asked.setdefault(s, []).append(entry)
    out = {}
    items_of = gt.item_of(data)
    for m in data["main_questions"]:
        out[m["key"]] = {"parent": m.get("parent") or None, "children": children.get(m["key"], []),
                         "checklist": m.get("checklist", []), "asked_by": asked.get(m["key"], [])}
        if m.get("options_from"):
            # asked per platform with that form's type and options (Art. 40(12) forms)
            out[m["key"]]["options_from"] = m["options_from"]
            out[m["key"]]["options_by_platform"] = {
                p["slug"]: {"question": q["key"], "input_type": q["input_type"], "options": q.get("options", [])}
                for p, q in gt.option_sources(data, m["key"])}
        if gt.is_list(m):
            # a list: its card is asked once per entry (e.g. per collaborator); each item is a MAIN question
            out[m["key"]]["items"] = gt.list_items(m)
            out[m["key"]]["card"] = m.get("card")
            out[m["key"]]["link_people"] = bool(m.get("link_people"))
            out[m["key"]]["link_by"] = m.get("link_by")  # the item whose answer finds a registered user
        if m["key"] in items_of:
            out[m["key"]]["item_of"] = items_of[m["key"]]
        if m.get("like"):
            out[m["key"]]["like"] = m["like"]
            chain = gt.like_chain(data, m["key"])
            out[m["key"]]["prefill_via_like"] = chain[2] if len(chain) > 2 else None
    return out


def list_report(data: dict) -> list[str]:
    """Markdown: per list, its card, and per item what mirrors it and which platform questions need it."""
    lines: list[str] = []
    mains = {m["key"]: m for m in data["main_questions"]}
    widths = {"full": "full", "half": "½", "third": "⅓"}
    for m in data["main_questions"]:
        if not gt.is_list(m):
            continue
        card, items = m.get("card") or {}, gt.list_items(m)
        uses = [(p, q) for p in data["platforms"] for q in p["questions"]
                if q["resolution"] == "mapped" and (q.get("list") or {}).get("key") == m["key"]]
        lim = " ".join(x for x in (card.get("min") and f"min {card['min']}", card.get("max") and f"max {card['max']}") if x)
        lines += [f"### {m['key']}: {m['text']}", "",
                  f"One fold per {card.get('noun') or 'entry'}, headed by its number and "
                  + (f"name ({' '.join(f'`{k}`' for k in card.get('name_from', []))})" if card.get("name_from") else "number only")
                  + f"; button “{card.get('add_label', '')}”{f', {lim}' if lim else ''}. "
                  + ("Entries can be linked idat users: an item is then filled the way its *like* question is prefilled "
                     "for the applicant, from the linked user's profile, affiliation and organisation."
                     + (f" The card asks `{m['link_by']}` first: its answer looks up a registered idat user, who is then linked."
                        if m.get("link_by") else "")
                     if m.get("link_people") else "Entries are typed in."), "",
                  "| Item | Width | Like | Prefilled from (for a linked user) | Needed by |", "|---|---|---|---|---|"]
        for e in card.get("questions", []):
            k = e["key"]
            chain = gt.like_chain(data, k)
            need = [f"{p['name']} {q['key']}" for p, q in uses if k in ((q.get("list") or {}).get("items") or [])] + [
                f"{p['name']} {q['key']} (direct)" for p in data["platforms"] for q in p["questions"]
                if q["resolution"] == "mapped" and not q.get("list") and k in q["src"]]
            lines.append(f"| `{k}` {mains.get(k, {}).get('text', '')} | {widths.get(e.get('width', 'full'), 'full')} | "
                         f"{f'`{chain[1]}`' if len(chain) > 1 else ''} | {f'`{chain[2]}`' if len(chain) > 2 else ('—' if m.get('link_people') else '')} | "
                         f"{', '.join(need) or '_nobody_'} |")
        lines += ["", "| Platform | Question | Items needed | Mode | Min | Max |", "|---|---|---|---|---|---|"]
        for p, q in uses:
            lq = q["list"]
            chosen = ", ".join(f"`{k}`" for k in lq["items"]) if lq.get("items") else ("none" if lq.get("items") == [] else "_not decided_")
            lines.append(f"| {p['name']} | {q['key']} | {chosen} | {lq.get('mode', 'joined')} | {lq.get('min') or ''} | {lq.get('max') or ''} |")
        direct = [(p, q) for p in data["platforms"] for q in p["questions"]
                  if q["resolution"] == "mapped" and not q.get("list") and set(q["src"]) & set(items)]
        if direct:
            lines += ["", "Mapped to item questions directly (the answers of all entries combined): "
                      + ", ".join(f"{p['name']} {q['key']} ({', '.join(k for k in q['src'] if k in items)})" for p, q in direct) + "."]
        lines.append("")
    return lines


def relations_report(data: dict) -> list[str]:
    """Markdown: the entities behind profile, affiliations, organisations and lists, for idat's developers."""
    lists = [m for m in data["main_questions"] if gt.is_list(m)]
    people = [m["key"] for m in lists if m.get("link_people")]
    return [
        "## Entities and relations", "",
        "What the mapper's data implies for idat's models (idat has only `User` today). Profile fields: `profile.json`;",
        "lists: `granularity.json` (`card`, `items`, `like`, `list`).", "",
        "- **User** (researcher profile, scope `profile`): one per account.",
        "- **Organisation** (scope `organisation`): one shared record per institution (ROR id where there is one);"
        " every account affiliated with it uses the same record.",
        "- **Affiliation** (scope `affiliation`): user × organisation, plus position, unit and verified e-mail."
        " A user has several; an application selects one (the primary by default), and the `org-*` and"
        " affiliation questions are prefilled from it and its organisation.",
        "- **Application**: one researcher, one selected affiliation, the selected platforms, the answers.",
        *(f"- **{m['text']}** (`{m['key']}`): entries of the application, one card each"
          + (", each either a linked User (with one of their affiliations) or a typed-in person with an organisation"
             if m.get("link_people") else ", typed in") + "." for m in lists), "",
        "```mermaid", "erDiagram",
        "  USER ||--o{ AFFILIATION : has",
        "  ORGANISATION ||--o{ AFFILIATION : employs",
        "  USER ||--o{ APPLICATION : submits",
        "  AFFILIATION ||--o{ APPLICATION : \"selected for\"",
        *(["  APPLICATION ||--o{ COLLABORATOR : lists",
           "  USER |o--o{ COLLABORATOR : \"linked as\"",
           "  ORGANISATION |o--o{ COLLABORATOR : \"works at\""] if people else []),
        *(["  APPLICATION ||--o{ FUNDING_SOURCE : lists"] if any(m["key"] == "funding-sources" for m in lists) else []),
        "```", "",
        "Open points for idat (not decided in the mapper):", "",
        "- Does a linked collaborator confirm before their details are sent to a platform?",
        "- Can a linked collaborator see or co-edit the application, or only their own entry?",
        "- Can an application name several affiliations of the applicant (some forms ask for organisation(s))?", "",
    ]


def seed_main(data: dict) -> list[dict]:
    out = []
    # in wizard order (flow); questions not in the flow keep their order at the end
    order = gt.flow_order(data)
    for m in sorted(data["main_questions"], key=lambda m: order.get(m["key"], len(order))):
        entry = {
            "id": m["key"], "text_en": m["text"], "category": m["category"],
            "type": m["input_type"],
            "granularity": m["granularity"].replace("-", "_"),
        }
        if m.get("help"):
            entry["help_text"] = m["help"]
        if m["options"] and m["input_type"] in ("selection", "multi_select"):
            entry["options"] = m["options"]
        if m["input_type"] == "list":
            entry["list"] = list_config(m)
        # asked only while other MAIN questions have given values (not unreviewed suggestions):
        # {"question", "values"} or {"all" | "any": [those]}, as stored
        if m.get("show_when") and not m.get("show_when_suggested"):
            entry["show_when"] = json.loads(json.dumps(m["show_when"]))
            # what platforms receive when the rule hid it
            if (m.get("when_hidden") or "").strip():
                entry["when_hidden"] = m["when_hidden"].strip()
        out.append(entry)
    return out


def list_config(m: dict) -> dict:
    """A list MAIN question's card as idat's ListConfig (form_field_types.py): its entry
    questions with their widths, noun, button label, naming questions and limits."""
    card = m.get("card") or {}
    config = {
        "type": "list",
        "entries": [{"key": q["key"], "width": q.get("width") or "full"} for q in card.get("questions", [])],
        "noun": card.get("noun") or "entry",
        "add_label": card.get("add_label") or "",
        "name_from": card.get("name_from") or [],
        "min": card.get("min") or 0,
    }
    if card.get("max"):
        config["max"] = card["max"]
    if card.get("link_by"):
        config["link_by"] = card["link_by"]
    return config


def seed_platform(platform: dict) -> list[dict]:
    out = []
    for q in platform["questions"]:
        req = q.get("required")
        out.append({
            "id": q["key"], "Question": q["text"],
            "Type": WB_TYPES.get(q["input_type"], "free form"),
            "Classification": CATEGORY_LABELS.get(q["category"], "General"),
            "category": CATEGORY_LABELS.get(q["category"], "General"),
            "MAIN_Question": ", ".join(q["src"]) if q["resolution"] == "mapped" else "",
            "Operation": q.get("operation") or "",
            "Required": "N/A" if req is None else ("TRUE" if req else "FALSE"),
            "Condition": q.get("condition_raw", ""),
            "Options": "; ".join(q["options"]) if q["options"] else "",
            "Details": q.get("details") or None,
            "Comments": q.get("comments") or None,
            "Resolution": q["resolution"],
        })
    return out


def ttl_literal(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"@en'


def orda_alignment(data: dict, base: str) -> tuple[str, str, list[str]]:
    """MAIN questions as SHACL property shapes on orda:DataAccessApplication.

    A MAIN question with an ORDA path becomes a sh:PropertyShape whose sh:path walks
    from the application to the answer; one without a path but with a term becomes a
    skos:Concept mapped to that term; the rest are listed as gaps.
    """
    snapshot = json.loads(gt.ORDA_TERMS.read_text()) if gt.ORDA_TERMS.exists() else {}
    prefixes = dict(snapshot.get("prefixes", {}))
    prefixes.update({"sh": "http://www.w3.org/ns/shacl#", "skos": "http://www.w3.org/2004/02/skos/core#",
                     "rdfs": "http://www.w3.org/2000/01/rdf-schema#", "orda": "https://w3id.org/orda#",
                     "q": base})
    warnings: list[str] = []

    def node(curie: str) -> str | None:
        if curie.startswith("<") and curie.endswith(">"):
            return curie
        prefix, _, local = curie.partition(":")
        return curie if prefix in prefixes and local else None

    def path_ttl(steps: list[tuple[str, bool]]) -> str | None:
        parts = []
        for curie, inverse in steps:
            n = node(curie)
            if n is None:
                return None
            parts.append(f"[ sh:inversePath {n} ]" if inverse else n)
        return parts[0] if len(parts) == 1 else "( " + " ".join(parts) + " )"

    shapes, concepts = [], []
    gaps = ["# ORDA gaps", "",
            "MAIN questions of the Integrated Data Access Tool without an ORDA path or term.",
            "Proposed terms come from the mapping editor; the workbook's ORDA_Mapping value is",
            "shown where one exists.", "",
            "| MAIN key | Question | Category | Proposed term | Workbook |", "|---|---|---|---|---|"]
    for m in data["main_questions"]:
        o = m.get("orda") or {}
        steps = gt.parse_path(o.get("path", ""))
        leaf = o.get("term") or (steps[-1][0] if steps and not steps[-1][1] else None)
        valid_key = KEY_RE.match(m["key"]) is not None
        if not steps and not leaf or not valid_key:
            gaps.append(f"| `{m['key']}` | {m['text']} | {CATEGORY_LABELS.get(m['category'], '')} "
                        f"| {o.get('proposed', '')} | {o.get('workbook', '')} |")
            if not valid_key and (steps or leaf):
                warnings.append(f"MAIN {m['key']!r}: key is not a valid IRI name; alignment not exported")
            continue
        props = []
        p = path_ttl(steps) if steps else None
        if steps and p is None:
            warnings.append(f"MAIN {m['key']}: ORDA path {o['path']!r} uses an unknown prefix; not exported")
            continue
        if p:
            props += ["a sh:PropertyShape", f"sh:path {p}", f"sh:name {ttl_literal(m['text'] or m['key'])}"]
            if m.get("help"):
                props.append(f"sh:description {ttl_literal(m['help'])}")
            if m.get("options") and m["input_type"] in ("selection", "multi_select"):
                props.append("sh:in ( " + " ".join(ttl_literal(x).removesuffix("@en") for x in m["options"]) + " )")
        else:
            props += ["a skos:Concept", f"skos:prefLabel {ttl_literal(m['text'] or m['key'])}"]
        leaf_node = node(leaf) if leaf and ":" in leaf and not leaf.startswith("http") else (f"<{leaf}>" if leaf else None)
        if leaf_node and o.get("match") in SKOS:
            props.append(f"{SKOS[o['match']]} {leaf_node}")
        block = f"q:{m['key']} " + " ;\n    ".join(props) + " ."
        (shapes if p else concepts).append((m["key"], block))

    out = [f"@prefix {k}: <{v}> ." for k, v in sorted(prefixes.items())]
    out += ["", "# MAIN questions of the Integrated Data Access Tool as SHACL property shapes on",
            "# orda:DataAccessApplication (the submitted application), aligned to ORDA "
            f"{snapshot.get('version', '')}.",
            "# Generated by mappings/tools/export_idat.py from mappings/ground_truth.json.", ""]
    if shapes:
        out.append("q:ApplicationShape a sh:NodeShape ;\n    sh:targetClass orda:DataAccessApplication ;\n"
                   "    rdfs:label \"Integrated Data Access Tool application content\"@en ;\n"
                   "    sh:property " + ",\n        ".join(f"q:{k}" for k, _ in shapes) + " .\n")
    out += [b + "\n" for _, b in shapes + concepts]
    return "\n".join(out), "\n".join(gaps) + "\n", warnings


def compare_with_idat(platform: dict, config: dict, report: list[str]) -> None:
    slug = platform.get("idat_fixture")
    if not slug:
        report.append(f"- {platform['name']}: no idat fixture yet (new platform for idat)")
        return
    current = json.loads((gt.VLOPSE_FIXTURES / f"{slug}.json").read_text())
    cur_m, new_m = current.get("mappings", {}), config["mappings"]
    added = sorted(set(new_m) - set(cur_m))
    removed = sorted(set(cur_m) - set(new_m))
    changed = sorted(k for k in set(new_m) & set(cur_m) if new_m[k] != cur_m[k])
    report.append(
        f"- {platform['name']} ({slug}.json): {len(new_m)} mappings "
        f"(+{len(added)} / -{len(removed)} / ~{len(changed)} vs current {len(cur_m)})"
    )
    seed_files = {p.stem.lower().replace(".com", ""): p for p in SEED_0003.glob("*.json")}
    seed = seed_files.get(slug)
    if seed:
        seeded = {e["id"]: e["Question"].strip() for e in json.loads(seed.read_text())}
        mismatched = [
            q["key"] for q in platform["questions"]
            if q["key"] in seeded and seeded[q["key"]].lower() != q["text"].strip().lower()
        ]
        missing = [q["key"] for q in platform["questions"] if q["key"] not in seeded]
        if mismatched or missing:
            report.append(
                f"  - question keys differ from idat's seeded VLOPSEQuestions: "
                f"{len(mismatched)} keys with other text, {len(missing)} keys not seeded. "
                f"Installing needs a data migration that reseeds this platform's questions."
            )


def profile_export(data: dict) -> dict:
    """Profile and affiliation fields (the spec for idat's models) and which MAIN answers each prefills."""
    users: dict[str, list[str]] = {}
    for m in data["main_questions"]:
        if m.get("prefill"):
            users.setdefault(m["prefill"], []).append(m["key"])
    lists = {m["key"]: {"link_people": bool(m.get("link_people")), "link_by": m.get("link_by"), "items": [
        {"key": k, "like": (gt.like_chain(data, k) + [None, None])[1], "prefill_via_like": (gt.like_chain(data, k) + [None, None, None])[2]}
        for k in gt.list_items(m)]} for m in data["main_questions"] if gt.is_list(m)}
    return {"scopes": gt.PREFILL_SCOPES, "lists": lists, "fields": [
        {"id": f"{f['scope']}.{f['key']}", "scope": f["scope"], "key": f["key"], "label": f["label"],
         "input_type": f.get("input_type", "text"), "in_idat": bool(f.get("in_idat")), "note": f.get("note", ""),
         "prefills": users.get(f"{f['scope']}.{f['key']}", []),
         # falls back to this field of the primary affiliation while the toggle is on (the default)
         **({"same_as": f["same_as"], "same_as_toggle": f.get("same_as_toggle", "")} if f.get("same_as") else {}),
         } for f in gt.profile_fields(data)]}


def categories(data: dict) -> list[dict]:
    """The groups. "legacy": the old QuestionCategory keys a group replaces."""
    return [{"key": c["key"], "label": c.get("label") or c["key"],
             "description": c.get("description", ""), "legacy": c.get("legacy", [])}
            for c in data.get("categories", [])]


def flow_export(data: dict) -> list[dict]:
    """The wizard's sections in order, each with its pages (title, description) of {key, width}; help is in help.json."""
    return [{"key": st["key"], "label": st.get("label") or st["key"], "icon": st.get("icon") or "layout-grid",
             "description": st.get("description", ""), "pages": st["pages"]}
            for st in gt.flow_layout(data)]


def limit_parts(c: dict) -> list[str]:
    n = "{:,}".format
    parts = [
        c.get("min_chars") is not None and f"at least {n(c['min_chars'])} characters",
        c.get("max_chars") is not None and f"at most {n(c['max_chars'])} characters",
        c.get("min_words") is not None and f"at least {n(c['min_words'])} words",
        c.get("max_words") is not None and f"at most {n(c['max_words'])} words",
        c.get("format"), ", ".join(c.get("file_types", [])),
        c.get("max_mb") is not None and f"at most {c['max_mb']} MB",
        c.get("max_files") is not None and f"at most {c['max_files']} file{'s' if c['max_files'] != 1 else ''}",
        c.get("max_months") is not None and f"at most {c['max_months']} months",
        c.get("min_items") is not None and f"at least {c['min_items']} items",
        c.get("max_items") is not None and f"at most {c['max_items']} items",
    ]
    return [x for x in parts if x]


def linked_limits(data: dict, key: str) -> list[tuple[dict, dict]]:
    """(platform, question) pairs mapped to MAIN *key* that record form limits (Art. 40(12))."""
    return [(p, q) for p in data["platforms"] if p.get("route", "art40-12") == "art40-12"
            for q in p["questions"]
            if q["resolution"] == "mapped" and key in q["src"]
            and any(k != "note" for k in (q.get("constraints") or {}))]


def limit_conflicts(data: dict, m: dict) -> list[str]:
    """Limits no single answer can meet (mirrors limitConflicts() in the editor)."""
    own = m.get("validation") or {}
    out = []
    for lo, hi, unit in (("min_chars", "max_chars", "characters"), ("min_words", "max_words", "words")):
        mins = [(own[lo], "IDAT")] if own.get(lo) is not None else []
        maxs = [(own[hi], "IDAT")] if own.get(hi) is not None else []
        for p, q in linked_limits(data, m["key"]):
            c = q["constraints"]
            if c.get(lo) is not None and len(q["src"]) == 1:
                mins.append((c[lo], f"{p['name']} {q['key']}"))
            if c.get(hi) is not None:
                maxs.append((c[hi], f"{p['name']} {q['key']}"))
        if mins and maxs and max(mins)[0] > min(maxs)[0]:
            (a, who_a), (b, who_b) = max(mins), min(maxs)
            out.append(f"{who_a} needs at least {a} {unit}, {who_b} allows at most {b}")
    return out


def limit_card_drafts(data: dict, m: dict) -> list[dict]:
    """Tip cards drafted from the form limits of the platform questions mapped to MAIN question m, as
    suggestions keyed "from_limits": "<slug>:<question key>" (the editor drafts the same text)."""
    mains = {x["key"]: x for x in data["main_questions"]}
    out = []
    for p, q in linked_limits(data, m["key"]):
        shared = len(q["src"]) > 1
        # a question composed from several MAIN answers: only its maxima, for the combined answer
        c = {k: v for k, v in q["constraints"].items() if k.startswith("max_")} if shared else q["constraints"]
        if not limit_parts(c):
            continue
        others = ", ".join(mains.get(k, {}).get("text", k) for k in q["src"] if k != m["key"])
        body = (f"{p['name']} asks for this together with {others} in one field: {', '.join(limit_parts(c))} for all of it."
                if shared else f"{p['name']} accepts {', '.join(limit_parts(c))} here.")
        out.append({"tone": "tip", "platform": p["slug"], "eyebrow": "", "body": body,
                    "footer": f"Source: {p['name']} application form ({q['key']})", "url": "",
                    "suggested": True, "from_limits": f"{p['slug']}:{q['key']}"})
    return out


def help_export(data: dict) -> dict:
    """Help-panel content: per group and per MAIN question, as stored (cards drafted from form limits
    are stored on the MAIN question like any other card)."""
    docs = {d["id"]: d for d in [*data.get("legal_documents", []), *data.get("ec_documents", [])]}
    passages = {f"{d['id']}#{p['id']}": (d, p) for d in data.get("legal_documents", []) for p in d.get("passages", [])}

    def cite(x: dict) -> dict:
        """A tip or card citing a document ("doc") or one of its passages ("passage", "<doc>#<id>"): the
        document's URL and title fill an empty url/source; a passage adds "citation" with the quoted clause and a
        link that opens the live page at it (a text fragment, in browsers that support them)."""
        if x.get("passage") in passages:
            d, p = passages[x["passage"]]
            x = {**x, "doc": x.get("doc") or d["id"],
                 "citation": {"doc": d["id"], "title": d.get("title", ""), "publisher": d.get("publisher", ""),
                              "url": d.get("url", ""), "label": p.get("label", ""), "quote": p["quote"],
                              "issue": p.get("issue", ""), "rating": p.get("rating", ""),
                              "fragment_url": passages_mod.fragment_url(d.get("url", ""), p["quote"])}}
        d = docs.get(x.get("doc") or "")
        if not d:
            return x
        x = dict(x)
        x["url"] = x.get("url") or d.get("url", "")
        if "source" in x or "title" in x:  # tips have a source line; cards keep their footer
            x["source"] = x.get("source") or f"{d.get('publisher', '')}: {d.get('title', '')}".strip(": ")
        return x

    def own(obj: dict) -> dict:
        return {"tips": [cite(t) for t in obj.get("tips", [])], "cards": [cite(c) for c in obj.get("cards", [])]}
    order = {t: i for i, t in enumerate(gt.CARD_TONES)}
    relevant = relevant_passages(data)
    questions = {}
    for m in data["main_questions"]:
        entry = own(m)
        entry["cards"] = sorted(entry["cards"], key=lambda c: order.get(c.get("tone"), 9))
        if relevant.get(m["key"]):  # clauses of the platforms' terms that bear on this answer: show those of the
            entry["passages"] = relevant[m["key"]]  # platforms the researcher selected
        if m.get("help") or entry["tips"] or entry["cards"] or entry.get("passages"):
            questions[m["key"]] = {"helper": m.get("help", ""), **entry}
    sections = {st["key"]: {"description": st.get("description", ""), **own(st)} for st in gt.flow(data)}
    # help on a legal document (its tips and cards), for a Terms step that explains each platform's documents
    documents = {d["id"]: own(d) for d in data.get("legal_documents", []) if d.get("tips") or d.get("cards")}
    return {"tones": gt.CARD_TONES, "sections": sections, "questions": questions, "documents": documents}


# The mapper's card tones say what a card is; idat's WizardInfo.Tone (<c-help.insight-card>) only
# says its colour. Each kind gets the idat colour closest to its Figma Help / Card look.
WIZARD_INFO_TONES = {"requirement": "neutral", "pitfall": "insight", "tip": "info", "community": "info"}
# WizardInfo.title is required: a card without an eyebrow takes its kind's label (Figma Help / Card)
CARD_TONE_TITLES = {"requirement": "What's required", "pitfall": "Common pitfall", "tip": "Tip",
                    "community": "Community insight"}
_MD_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
_MD_BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_MD_ITALIC = re.compile(r"(?<![*\w])\*(?=\S)(.+?)(?<=\S)\*(?![*\w])")


def plain_text(markup: str) -> str:
    """Help markup as the plain text idat's help panel shows (body|linebreaksbr): **bold** and
    *italic* lose their stars, [text](url) becomes "text (url)"; lines and "- " items stay."""
    text = _MD_LINK.sub(lambda m: m[1] if m[1] == m[2] else f"{m[1]} ({m[2]})", markup or "")
    return _MD_ITALIC.sub(r"\1", _MD_BOLD.sub(r"\1", text)).strip()


def wizard_infos_export(data: dict, help_: dict, warn: list[str]) -> list[dict]:
    """help.json's section and question help as idat WizardInfo records (dsa40_wizard/models.py):
    cards → presentation "card" with an idat tone, tips → "accordion". Targets by key, not pk:
    "sections" (QuestionCategory values) and "dsa_questions" (DSAQuestion.key). The same text on
    several targets is one record. Help on legal documents has no target in idat yet: left out."""
    platform_names = {p["slug"]: p["name"] for p in data["platforms"]}
    sections_ok = set(gt.category_keys(data)) | {"general"}
    records: dict[tuple, dict] = {}

    def body_of(x: dict, source: str) -> str:
        body = plain_text(x.get("body", ""))
        if source:
            source = plain_text(source)
            body += "\n\n" + (source if source.lower().startswith("source") else f"Source: {source}")
        if x.get("url") and x["url"] not in body:
            body += ("\n" if source else "\n\n") + x["url"]
        return body

    def add(target: str, key: str, x: dict, card: bool, order: int) -> None:
        if card:
            title = x.get("eyebrow") or CARD_TONE_TITLES.get(x.get("tone"), "Tip")
            if x.get("platform"):  # WizardInfo can't be limited to a platform: name it
                title = f"{platform_names.get(x['platform'], x['platform'])} · {title}"
            rec = {"presentation": "card", "tone": WIZARD_INFO_TONES.get(x.get("tone"), "info"),
                   "title": title, "body": body_of(x, x.get("footer", ""))}
        else:
            rec = {"presentation": "accordion", "tone": "", "title": x.get("title", ""),
                   "body": body_of(x, x.get("source", ""))}
        if len(rec["title"]) > 255:
            warn.append(f"help on {key}: title longer than WizardInfo.title (255): {rec['title'][:40]}…")
        same = records.setdefault((rec["presentation"], rec["tone"], rec["title"], rec["body"]), {
            **rec, "order": order, "steps": [], "sections": [], "dsa_questions": [], "vlopse_questions": [],
            "suggested": False, "platform": x.get("platform") or ""})
        same["order"] = min(same["order"], order)
        same["suggested"] = same["suggested"] or bool(x.get("suggested"))
        if key not in same[target]:
            same[target].append(key)

    for target, entries in (("sections", help_["sections"]), ("dsa_questions", help_["questions"])):
        for key, entry in entries.items():
            if target == "sections" and key not in sections_ok:
                warn.append(f"help of section {key!r}: not an idat QuestionCategory, left out of wizard_infos.json")
                continue
            # cards first (in tone order, as help_export sorted them), then tips; 10 apart for edits in the admin
            for i, c in enumerate(entry.get("cards", [])):
                add(target, key, c, True, 10 * i)
            for i, t in enumerate(entry.get("tips", [])):
                add(target, key, t, False, 10 * (len(entry.get("cards", [])) + i))
    return list(records.values())


def doc_platforms(data: dict) -> dict[str, list[str]]:
    """The platforms a legal document belongs to: those whose questions' consent items cite it, else its publisher
    when that is a platform slug. Laws and reference texts belong to none (they apply to every platform)."""
    slugs = {p["slug"] for p in data["platforms"]}
    out: dict[str, list[str]] = {}
    for p in data["platforms"]:
        for q in p["questions"]:
            for c in q.get("consents", []):
                for i in c.get("docs", []):
                    if p["slug"] not in out.setdefault(i, []):
                        out[i].append(p["slug"])
    for d in data.get("legal_documents", []):
        if not out.get(d["id"]) and d.get("publisher") in slugs:
            out[d["id"]] = [d["publisher"]]
    return out


def relevant_passages(data: dict) -> dict[str, list[dict]]:
    """{MAIN key: passages whose relevant_to names it}, each with its platforms ([] = all), beyond-rated first."""
    plats = doc_platforms(data)
    out: dict[str, list[dict]] = {}
    for d in data.get("legal_documents", []):
        for p in d.get("passages", []):
            if p.get("suggested"):
                continue  # not reviewed yet
            item = {"ref": f"{d['id']}#{p['id']}", "doc": d["id"], "title": d.get("title", ""),
                    "platforms": [] if d.get("kind") in ("law", "reference") else plats.get(d["id"], []),
                    "label": p.get("label", ""), "quote": p["quote"], "issue": p.get("issue", ""),
                    "rating": p.get("rating", ""), "url": d.get("url", ""),
                    "fragment_url": passages_mod.fragment_url(d.get("url", ""), p["quote"])}
            for k in p.get("relevant_to", []):
                out.setdefault(k, []).append(item)
    rank = {"beyond": 0, "unclear": 1, "within": 2}
    for k in out:
        out[k].sort(key=lambda x: rank.get(x["rating"], 3))
    return out


def validation_export(data: dict) -> dict:
    main = {m["key"]: m["validation"] for m in data["main_questions"] if m.get("validation")}
    platforms = {}
    for p in data["platforms"]:
        rules = {q["key"]: {**q["constraints"], **({"suggested": True} if q.get("constraints_suggested") else {})}
                 for q in p["questions"] if q.get("constraints")}
        if rules:
            platforms[p["slug"]] = rules
    return {"main": main, "platforms": platforms}


def legal_export(data: dict) -> dict:
    """Legal documents, and for each platform question what it asks people to agree to."""
    used: dict[str, list[str]] = {}
    questions = []
    for p in data["platforms"]:
        for q in p["questions"]:
            if not q.get("consents"):
                continue
            questions.append({"platform": p["slug"], "route": p.get("route", "art40-12"), "question": q["key"],
                              "text": q["text"], "required": q.get("required"), "consents": q["consents"]})
            for c in q["consents"]:
                for ref in c.get("docs", []):
                    used.setdefault(ref, [])
                    if f"{p['slug']} {q['key']}" not in used[ref]:
                        used[ref].append(f"{p['slug']} {q['key']}")
    docs = [{**d, "used_by": used.get(d["id"], [])} for d in data.get("legal_documents", [])]
    return {"documents": docs, "questions": questions, "handover": handover_export(data)}


def handover_export(data: dict) -> list[dict]:
    """Questions answered on the platform's own form (resolution "on-platform"), per platform: what the researcher
    will be asked to agree to there, with the documents and the clauses (passages) each item covers. For idat's
    Terms step and the handover checklist; nothing is collected or sent for them."""
    docs = {d["id"]: d for d in data.get("legal_documents", [])}
    passages = {f"{d['id']}#{p['id']}": p for d in data.get("legal_documents", []) for p in d.get("passages", [])}
    out = []
    for p in data["platforms"]:
        for q in p["questions"]:
            if q.get("resolution") != "on-platform":
                continue
            items = []
            for c in q.get("consents", []):
                items.append({
                    "kind": c.get("kind"), "text": c.get("text", ""), "optional": bool(c.get("optional")),
                    "documents": [{"id": i, "title": docs[i].get("title", ""), "url": docs[i].get("url", "")}
                                  for i in c.get("docs", []) if i in docs],
                    "passages": [{"ref": r, "label": passages[r].get("label", ""), "quote": passages[r]["quote"],
                                  "issue": passages[r].get("issue", ""), "rating": passages[r].get("rating", ""),
                                  "relevant_to": passages[r].get("relevant_to", []),
                                  "fragment_url": passages_mod.fragment_url(docs[r.split("#")[0]].get("url", ""), passages[r]["quote"])}
                                 for r in c.get("passages", []) if r in passages]})
            out.append({"platform": p["slug"], "route": p.get("route", "art40-12"), "question": q["key"], "text": q["text"],
                        "required": q.get("required") is not False, "items": items})
    return out


def legal_report(legal: dict) -> list[str]:
    open_docs = [d for d in legal["documents"]
                 if (d["status"] != "found" or not d.get("url")) and d.get("kind") not in ("law", "reference")]
    lines = ["## Legal documents", "",
             f"{len(legal['documents'])} documents, referred to by {len(legal['questions'])} platform questions.", ""]
    ho = legal.get("handover", [])
    if ho:
        lines += [f"{len(ho)} questions are answered on the platform's own form (resolution on-platform): no mapping is "
                  "exported for them; legal.json \"handover\" lists what each asks the researcher to agree to.", "",
                  "idat follow-up (not done by this export): stop asking legal-consent / legal-agreement in the wizard, "
                  "migrate or drop the answers already given to them, and show the handover items in a Terms step and "
                  "on the platform's preview.", ""]
    if open_docs:
        lines += ["Not found or not confirmed:", "",
                  *(f"- {d['title']} ({d['status']}): {d.get('url') or 'no URL'}. {d.get('note', '')}".rstrip() for d in open_docs), ""]
    return lines


def art40_12_only(data: dict) -> list[str]:
    """Drop the Art. 40(4) route and ORDA from *data* in place; returns the MAIN keys removed
    because no Art. 40(12) platform question uses them (other unused MAIN questions are kept)."""
    portal = [p for p in data["platforms"] if p.get("route", "art40-12") != "art40-12"]
    data["platforms"] = [p for p in data["platforms"] if p not in portal]
    used = {s for p in data["platforms"] for q in p["questions"] for s in q["src"]}
    used |= {c["question_id"] for p in data["platforms"] for q in p["questions"] for c in q.get("conditions", [])}
    only_portal = {s for p in portal for q in p["questions"] for s in q["src"]} - used
    data["main_questions"] = [m for m in data["main_questions"] if m["key"] not in only_portal]
    for m in data["main_questions"]:
        m.pop("orda", None)
        m.pop("checklist", None)
        if m.get("parent") in only_portal:
            m["parent"] = None
    data["checklists"] = []
    return sorted(only_portal)


def strip_route(value):
    """Remove "route" keys (all exported platforms are Art. 40(12))."""
    if isinstance(value, dict):
        return {k: strip_route(v) for k, v in value.items() if k != "route"}
    if isinstance(value, list):
        return [strip_route(v) for v in value]
    return value


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--question-base", default=QUESTION_BASE, help="IRI namespace for MAIN questions")
    ap.add_argument("--install", action="store_true",
                    help="copy vlopses/*.json of platforms with an idat fixture into idat")
    ap.add_argument("--art40-12-only", action="store_true",
                    help="leave out the Art. 40(4) DSA Data Access Portal and the ORDA alignment")
    args = ap.parse_args()

    data = gt.load(args.file)
    errors = gt.validate(data)
    if errors:
        print("ground truth is invalid, fix in the editor first:", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return 1

    only12 = args.art40_12_only
    if only12 and args.install:
        print("--art40-12-only is for handing over an export; it can't be combined with --install", file=sys.stderr)
        return 1
    dropped_main = art40_12_only(data) if only12 else []

    CATEGORY_LABELS.update(gt.category_labels(data))
    MAINS.update({m["key"]: m for m in data["main_questions"]})
    out: Path = args.out
    if out.exists():
        shutil.rmtree(out)
    (out / "vlopses" / "services").mkdir(parents=True)
    (out / "forms").mkdir()
    (out / "seed" / "0003_initial_data_vlopse_questions").mkdir(parents=True)
    if not only12:
        (out / "orda").mkdir()

    warn: list[str] = []
    diff: list[str] = []
    implemented = IMPLEMENTED
    used_ops = set()
    gran = granularity(data)
    if only12:
        gran = strip_route({k: {f: v for f, v in e.items() if f != "checklist"} for k, e in gran.items()})
    write_json(out / "granularity.json", gran)
    write_json(out / "categories.json", categories(data))
    flow_ = flow_export(data)
    write_json(out / "flow.json", flow_)
    known_icons = gt.idat_icons()
    for st in flow_:
        if known_icons and st["icon"] not in known_icons:
            # <c-icon> raises on unknown names: the section would break the wizard sidebar
            warn.append(f"section {st['key']!r}: icon {st['icon']!r} is not in idat/assets/icons/allowlist.json")
    write_json(out / "profile.json", profile_export(data))
    help_ = help_export(data)
    write_json(out / "help.json", help_)
    wizard_infos = wizard_infos_export(data, help_, warn)
    write_json(out / "seed" / "wizard_infos.json", wizard_infos)
    write_json(out / "validation.json", validation_export(data))
    legal = legal_export(data)
    write_json(out / "legal.json", strip_route(legal) if only12 else legal)
    for p in data["platforms"]:
        if p.get("route", "art40-12") != "art40-12":
            # the DSA Data Access Portal (Art. 40(4)) is one form, not a platform: no VLOPSE fixture
            write_json(out / "seed" / "0003_initial_data_vlopse_questions" / f"{p['name']}.json", seed_platform(p))
            continue
        config = platform_config(p, warn)
        used_ops |= {v["operation"] for v in config["mappings"].values() if isinstance(v, dict) and v.get("operation")}
        write_json(out / "vlopses" / f"{p['slug']}.json", config)
        if len(p.get("services") or []) > 1:
            form_questions_csv(out / "forms" / f"{p['slug']}-questions.csv", p)
        if p.get("service_question"):
            for svc in gt.services(p):
                write_json(out / "vlopses" / "services" / f"{svc['key']}.json", service_config(p, svc, warn))
        write_json(out / "seed" / "0003_initial_data_vlopse_questions" / f"{p['name']}.json",
                   seed_platform(p))
        compare_with_idat(p, config, diff)
    write_json(out / "providers.json", providers_export(data))
    vlopses, vlopse_diff = vlopse_seed(data, warn)
    write_json(out / "seed" / "vlopses.json", vlopses)
    write_json(out / "seed" / "0002_initial_data_dsa_questions.json", seed_main(data))
    if not only12:
        ttl, gaps, orda_warnings = orda_alignment(data, args.question_base)
        warn.extend(orda_warnings)
        (out / "orda" / "main_orda_alignment.ttl").write_text(ttl, encoding="utf-8")
        (out / "orda" / "orda_gaps.md").write_text(gaps, encoding="utf-8")

    for op in sorted(used_ops - implemented):
        warn.insert(0, f"operation {op!r} is used but not implemented in validation/operator.py")
    qs = [q for p in data["platforms"] for q in p["questions"]]
    counts = {r: sum(q["resolution"] == r for q in qs) for r in gt.RESOLUTIONS}
    report = [
        "# Export report", "",
        f"Source: `{args.file.name}` ({data.get('source', '')})", "",
        "Platform questions: " + ", ".join(f"{v} {k}" for k, v in counts.items()), "",
        *(["Scope: Art. 40(12) platforms only. Left out: the Art. 40(4) DSA Data Access Portal, checklist",
           "links, the ORDA alignment, and the MAIN questions only the Portal asks"
           + (f" ({', '.join(f'`{k}`' for k in dropped_main)})." if dropped_main else "."), ""] if only12 else []),
        "## Compared with idat's current fixtures", "", *diff, "",
        "## Platforms (`seed/vlopses.json`)", "",
        "One Vlopse per Art. 40(12) form, in the format of `idat/vlopse/migrations/data/0002_initial_data.json`, "
        "with operator, platform_type and logo (Vlopse fields since vlopse migration 0003). Migration 0002 runs "
        "before those fields exist: installing needs a new data migration after 0003 that runs "
        "`Vlopse.objects.update_or_create(name=…, defaults=…)` per entry. Changes against idat's seed:", "",
        *(vlopse_diff or ["- none"]), "",
        "## Warnings", "", *(f"- {w}" for w in warn or ["none"]), "",
    ]
    report += legal_report(legal)
    groups = categories(data)
    new_keys = [g["key"] for g in groups if g["key"] not in gt.CATEGORIES]
    gone = [k for k in gt.CATEGORIES if k not in gt.legacy_categories(data) or gt.legacy_categories(data)[k] != k]
    prof = profile_export(data)
    missing = [f for f in prof["fields"] if not f["in_idat"]]
    report += ["## Profile fields", "",
               f"{len(prof['fields'])} fields ({', '.join(f'{sum(f["scope"] == s for f in prof["fields"])} {s}' for s in prof['scopes'])}); "
               f"{sum(len(f['prefills']) for f in prof['fields'])} MAIN questions are prefilled from them.", ""]
    if missing:
        report += ["Not in idat's models yet (prefilling from them needs the field first):", "",
                   *(f"- `{f['id']}` {f['label']}" + (f" → prefills {', '.join(f['prefills'])}" if f["prefills"] else "") for f in missing), ""]
    toggles: dict[str, list[dict]] = {}
    for f in prof["fields"]:
        if f.get("same_as"):
            toggles.setdefault(f["same_as_toggle"], []).append(f)
    for name, fs in toggles.items():
        report += [f"Toggle `{name}` (\"Same as institution\", on by default): "
                   + ", ".join(f"`{f['id']}` ← `{f['same_as']}`" for f in fs)
                   + ". While it is on, idat fills these from the primary affiliation's organisation; the profile needs a boolean "
                   f"`{name}_same_as_institution` (default True).", ""]
    report += ["## Groups", "", f"{len(groups)} groups: " + ", ".join(f"{g['label']} (`{g['key']}`)" for g in groups), ""]
    steps = flow_export(data)
    in_flow = gt.flow_order(data)
    off = [m["key"] for m in data["main_questions"] if m["key"] not in in_flow]
    report += ["## Wizard flow", "",
               f"{len(steps)} sections (`flow.json`), separate from the groups. idat still builds its wizard sections",
               "from `DSAQuestion.category` (the groups) and has no pages; the seed lists questions in flow order.",
               "Reading `flow.json` (sections, pages, widths) needs a wizard change:", "",
               *(f"- {st['label']} (`{st['key']}`): " + " | ".join(f"{pg['title'] or f'page {i}'} ({len(pg['questions'])})"
                                                              for i, pg in enumerate(st["pages"], 1)) for st in steps), ""]
    if off:
        report += [f"Not in the flow (idat would not ask them): {', '.join(f'`{k}`' for k in off)}", ""]
    if new_keys or gone:
        report += ["idat's `QuestionCategory` (models.py) still has the old keys. Installing these groups needs",
                   "a model change and a data migration that maps the old keys (`legacy`) to the groups:", "",
                   *(f"- new group `{k}`" for k in new_keys),
                   *(f"- old key `{k}` → `{gt.legacy_categories(data).get(k, '(none: questions fall back to general)')}`" for k in gone), ""]
    conflicts = [(m["key"], c) for m in data["main_questions"] for c in limit_conflicts(data, m)]
    if conflicts:
        report += ["## Platform limits no single answer can meet", "",
                   *(f"- `{k}`: {c}" for k, c in conflicts), ""]
    n_help = sum(1 for v in help_["questions"].values() if v["helper"] or v["tips"] or any(not c.get("from_limits") for c in v["cards"]))
    sugg = sum(1 for m in data["main_questions"] for x in [*m.get("tips", []), *m.get("cards", [])] if x.get("suggested"))
    sugg += sum(1 for c in data.get("categories", []) for x in [*c.get("tips", []), *c.get("cards", [])] if x.get("suggested"))
    cons_sugg = sum(1 for p in data["platforms"] for q in p["questions"] if q.get("constraints_suggested"))
    report += ["## Help and validation", "",
               f"- {n_help} of {len(data['main_questions'])} MAIN questions have their own help; {sugg} help texts are suggestions not reviewed yet.",
               f"- {cons_sugg} platform limits are suggestions not reviewed yet.", ""]
    report += relations_report(data)
    item_fields = list_report(data)
    if item_fields:
        report += ["## Lists", "",
                   "Seeded as input type list (ListConfig); the entry questions each rule needs are its item_fields.", "", *item_fields]
    (out / "report.md").write_text("\n".join(report), encoding="utf-8")

    if args.install:
        for name in ("categories.json", "flow.json", "help.json", "validation.json"):
            shutil.copy(out / name, gt.FORM_HANDLER / "fixtures" / name)
        # MAIN questions: `manage.py load_questions` (and migration 0009) upsert them
        shutil.copy(out / "seed" / "0002_initial_data_dsa_questions.json",
                    gt.FORM_HANDLER / "fixtures" / "dsa_questions.json")
        # platform questions: `manage.py load_questions` (and migration 0010) reseed them
        gt.VLOPSE_QUESTION_FIXTURES.mkdir(exist_ok=True)
        for p in data["platforms"]:
            if p.get("idat_fixture"):
                shutil.copy(out / "vlopses" / f"{p['slug']}.json",
                            gt.VLOPSE_FIXTURES / f"{p['idat_fixture']}.json")
                shutil.copy(out / "seed" / "0003_initial_data_vlopse_questions" / f"{p['name']}.json",
                            gt.VLOPSE_QUESTION_FIXTURES / f"{p['idat_fixture']}.json")
        print(f"installed fixtures into {gt.VLOPSE_FIXTURES}")

    print("\n".join(report))
    print(f"wrote {out}")
    return 0


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
