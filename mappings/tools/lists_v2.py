#!/usr/bin/env python3
"""Lists, second version: one shape for list mappings, a page-like card, shared organisations.

    python3 mappings/tools/lists_v2.py [--file ground_truth.json] [--dry-run]

Before, a list (collab-list, funding-sources) was a MAIN question with "items" (MAIN keys), and a
platform question mapped to it carried "fields" ({list: [item keys]}), "per_item" and "max_items".
"fields": [] meant both "needs none" and "not looked at yet". Now:

- The list question has input_type "list" and a "card" laid out like a wizard page (Figma 03.7):
  {"name_from", "noun", "add_label", "description", "min", "max", "questions": [{"key", "width"}]}: an
  entry is headed by its number and its name (the answers of name_from, "2 Jonas Berg"). The card's
  questions are the items ("items" goes). First/last name and start/end dates get half width.
- A platform question mapped to a list has "list": {"key", "items": [...] | null, "mode", "min", "max"}:
  "items" null = not decided yet (the five funding questions that had []: they ask for funding in free
  text, so which details they need is open; a CHECK note says so), "mode" "per-item" where the form
  repeats its question per entry (was per_item), "max" (was max_items). "fields_suggested" -> "suggested".
- Profile: the organisation of an affiliation is its own scope, shared by every account affiliated with
  it. affiliation.organisation/country/state/city become organisation.name/country/state/city (the
  prefill and same_as pointing at them follow); organisation.type/website/ror_id/street/postcode are
  added and suggested as prefill for org-type, org-website, org-id, org-addr-street, org-addr-postcode;
  org-role gets affiliation.position as a suggestion (collab-role mirrors org-role).
- collab-list gets "link_people": true: an entry can be a linked idat user, whose items are filled the
  way their "like" question is prefilled for the applicant.

A backup goes to .backups/ground_truth.before-lists-v2.json. Running it again changes nothing.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

# Figma 03.7: an entry is headed by its number and name ("2 Jonas Berg"); "Add researcher"; "3 of 9 researchers"
CARDS = {
    "collab-list": {"name_from": ["collab-first-name", "collab-last-name"], "noun": "researcher", "add_label": "Add researcher"},
    "funding-sources": {"name_from": ["funding-source-name"], "noun": "funding source", "add_label": "Add funding source"},
}
HALF = {"collab-first-name", "collab-last-name", "funding-start", "funding-end"}
LINK_PEOPLE = {"collab-list"}
UNDECIDED_NOTE = "CHECK: which funding details does this question need? (was “none”, never decided)"
G45_NOTE = "CHECK: asks for the e-mail only, but also picks collab-organisation"

# affiliation.<old> -> organisation.<new>
TO_ORGANISATION = {"organisation": "name", "country": "country", "state": "state", "city": "city"}
NEW_ORG_FIELDS = [
    ("type", "Type of organisation", "selection", "org-type"),
    ("website", "Website", "text", "org-website"),
    ("ror_id", "Organisation identifier (ROR id)", "text", "org-id"),
    ("street", "Street and number", "text", "org-addr-street"),
    ("postcode", "Postcode", "text", "org-addr-postcode"),
]
SUGGEST = {"org-role": "affiliation.position"}


def migrate(data: dict, log: list[str]) -> None:
    mains = {m["key"]: m for m in data["main_questions"]}

    # 1. lists: items -> card
    for m in data["main_questions"]:
        if "items" not in m:
            continue
        texts = CARDS.get(m["key"], {"name_from": [], "noun": "entry", "add_label": "Add entry"})
        m["card"] = {"name_from": [], "noun": texts["noun"], "add_label": texts["add_label"], "description": "", "min": 0, "max": None,
                     "questions": [{"key": k, "width": "half" if k in HALF else "full"} for k in m.pop("items")]}
        m["card"]["name_from"] = [k for k in texts["name_from"] if k in gt.list_items(m)]
        if m.get("input_type") != "list":
            m["input_type"] = "list"
            m["edited"] = True  # a workbook re-import keeps it
        if m["key"] in LINK_PEOPLE:
            m["link_people"] = True
        log.append(f"MAIN {m['key']}: input_type list, card with {len(m['card']['questions'])} questions")

    # 1b. cards of the first version had a "title" ("Collaborator {n}"): the entry's name replaces it (Figma 03.7)
    for m in data["main_questions"]:
        card = m.get("card")
        if isinstance(card, dict) and "title" in card:
            texts = CARDS.get(m["key"], {"name_from": [], "noun": "entry", "add_label": "Add entry"})
            del card["title"]
            card.setdefault("name_from", [k for k in texts["name_from"] if k in gt.list_items(m)])
            card.setdefault("noun", texts["noun"])
            if (card.get("add_label") or "").startswith("+ Add another"):
                card["add_label"] = texts["add_label"]
            m["card"] = {k: card[k] for k in ("name_from", "noun", "add_label", "description", "min", "max", "questions") if k in card}
            log.append(f"MAIN {m['key']}: card named by {', '.join(card['name_from']) or 'its number'}")

    # 2. platform questions: fields/per_item/max_items -> list
    for p in data["platforms"]:
        for q in p["questions"]:
            if not any(k in q for k in gt.OLD_LIST_Q_KEYS):
                continue
            fields = q.pop("fields", None) or {}
            per_item, mx, sugg = q.pop("per_item", None), q.pop("max_items", None), q.pop("fields_suggested", None)
            if len(fields) > 1:
                raise SystemExit(f"{p['name']} {q['key']}: several lists in fields; decide by hand")
            if not fields:
                lst = next((s for s in q.get("src", []) if gt.is_list(mains.get(s))), None)
                if not lst:
                    log.append(f"{p['name']} {q['key']}: leftover {fields or per_item or mx or sugg!r} without a list source dropped")
                    continue
                fields = {lst: None}
            (lst, chosen), = fields.items()
            entry = {"key": lst, "items": list(chosen) if chosen else None, "mode": "per-item" if per_item else "joined"}
            if mx:
                entry["max"] = mx
            if sugg:
                entry["suggested"] = True
            q["list"] = entry
            if chosen == []:
                q["note"] = f"{UNDECIDED_NOTE}; {q['note']}" if q.get("note") else UNDECIDED_NOTE
                log.append(f"{p['name']} {q['key']}: {lst} items [] -> not decided (CHECK note)")
            if p["slug"] == "google" and q["key"] == "G45" and "collab-organisation" in (chosen or []) \
                    and not (q.get("note") or "").startswith("CHECK"):
                q["note"] = f"{G45_NOTE}; {q['note']}" if q.get("note") else G45_NOTE
            log.append(f"{p['name']} {q['key']}: list {entry}")

    # 3. profile: shared organisation scope
    fields = data.get("profile_fields")
    if isinstance(fields, list):
        renames = {}
        for f in fields:
            if f.get("scope") == "affiliation" and f.get("key") in TO_ORGANISATION:
                old = f"affiliation.{f['key']}"
                f["scope"], f["key"] = "organisation", TO_ORGANISATION[f["key"]]
                renames[old] = f"organisation.{f['key']}"
        for old, new in renames.items():
            log.append(f"profile field {old} -> {new}")
        for f in fields:
            if f.get("same_as") in renames:
                f["same_as"] = renames[f["same_as"]]
        for m in data["main_questions"]:
            for k in ("prefill", "prefill_rejected"):
                if m.get(k) in renames:
                    m[k] = renames[m[k]]
        have = {f"{f.get('scope')}.{f.get('key')}" for f in fields}
        for key, label, itype, question in NEW_ORG_FIELDS:
            fid = f"organisation.{key}"
            if fid not in have:
                fields.append({"scope": "organisation", "key": key, "label": label, "input_type": itype,
                               "in_idat": False, "note": "shared organisation record"})
                log.append(f"profile field {fid} added")
            m = mains.get(question)
            if m and not m.get("prefill") and m.get("prefill_rejected") != fid:
                m["prefill"], m["prefill_suggested"] = fid, True
                log.append(f"MAIN {question}: prefill {fid} suggested")
        for question, fid in SUGGEST.items():
            m = mains.get(question)
            if m and not m.get("prefill") and m.get("prefill_rejected") != fid and fid in have:
                m["prefill"], m["prefill_suggested"] = fid, True
                log.append(f"MAIN {question}: prefill {fid} suggested")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    log: list[str] = []
    migrate(data, log)
    print("\n".join(log) or "nothing to do")
    errors = gt.validate(data)
    if errors:
        print("\n".join(errors))
        return 1
    if log and not args.dry_run:
        backup = args.file.parent / ".backups" / f"{args.file.stem}.before-lists-v2.json"
        if not backup.exists():
            backup.parent.mkdir(exist_ok=True)
            shutil.copy2(args.file, backup)
        gt.dump(data, args.file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
