#!/usr/bin/env python3
"""Turn attributes into questions: lists get item questions, composite answers get narrower questions.

    python3 mappings/tools/item_questions.py [--file ground_truth.json] [--dry-run]

Before, a MAIN question's "fields" (attributes, each {key, label, input_type, like}) stood for two things:
- the items of a LIST (several collaborators, several funding sources): now the list's "items" names MAIN
  questions asked once per item, in a block with "+ Add another" in the wizard. collab-list's attributes
  pointed at the researcher's own questions (first-name …): collaborators get their own item questions
  (collab-first-name …, "like" names the question they resemble). funding-sources' attributes already were
  MAIN questions; funding-eu and funding-country (narrower questions so far) describe one source too and
  become items. Items are asked inside their list's block, so they leave the wizard flow. A platform
  question's "fields" ({list: [item keys]}) keeps saying which items' answers it needs.
- the parts of ONE composite answer (research-summary, tom-general, tom-data-storage, credentials): these
  become narrower questions ("parent"). A platform question that picked some parts is now mapped to
  those parts (several sources: operation make-report if it had none; relation coarser).

Running it again changes nothing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

LISTS = ("collab-list", "funding-sources")
EXTRA_ITEMS = {"funding-sources": ["funding-eu", "funding-country"]}
COLLAB_KEYS = {"first-name": "collab-first-name", "last-name": "collab-last-name", "organisation": "collab-organisation",
               "email": "collab-email", "profile-url": "collab-profile-url", "role": "collab-role",
               "discipline": "collab-discipline"}
COMPOSITES = ("tom-general", "tom-data-storage", "research-summary", "credentials")  # tom-general first: tom-data-storage refines it


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    mains = data["main_questions"]
    by_key = {m["key"]: m for m in mains}
    log: list[str] = []
    renames: dict[str, dict[str, str]] = {}

    for key in LISTS:
        lst = by_key.get(key)
        if not lst or not lst.get("fields"):
            continue
        items, rename = [], {}
        at = mains.index(lst) + 1
        for f in lst["fields"]:
            if key == "collab-list":
                like = by_key.get(f.get("like") or "")
                new_key = COLLAB_KEYS.get(f["key"], f"collab-{f['key']}")
                if new_key not in by_key:
                    q = {"key": new_key, "text": f.get("label") or f["key"], "category": lst["category"],
                         "input_type": f.get("input_type") or "text",
                         "options": list(like.get("options", [])) if like and f.get("input_type") in ("selection", "multi_select") else [],
                         "granularity": "general", "help": "", "comments": f"each collaborator (item of {key})",
                         "orda": {"term": (like or {}).get("orda", {}).get("term"), "match": "related", "path": "",
                                  "workbook": "", "proposed": "", "suggested": False},
                         "origin": "new", "status": "draft", "parent": "", "checklist": [],
                         **({"like": like["key"]} if like else {})}
                    mains.insert(at, q)
                    by_key[new_key] = q
                    log.append(f"+ {new_key}: “{q['text']}” (item of {key}; like {q.get('like', '—')})")
                at = mains.index(by_key[new_key]) + 1
                rename[f["key"]] = new_key
                items.append(new_key)
            else:
                items.append(f.get("like") or f["key"])
                rename[f["key"]] = items[-1]
        for extra in EXTRA_ITEMS.get(key, []):
            if extra in by_key and extra not in items:
                items.append(extra)
        for k in items:
            item = by_key[k]
            if item.get("parent") == key:
                item["parent"] = ""
                log.append(f"~ {k}: no longer a narrower question of {key}, an item of it")
        lst["items"] = items
        lst.pop("fields", None)
        lst.pop("fields_suggested", None)
        renames[key] = rename
        log.append(f"~ {key}: list with items {', '.join(items)}")
        left = [m["key"] for m in mains if m.get("parent") == key]
        if left:
            log.append(f"  {key} still has narrower questions: {', '.join(left)} (check: item or not?)")
        # items are asked in the list's block, not on a page of their own
        for st in gt.flow(data):
            for pg in st.get("pages", []):
                gone = [q["key"] for q in pg.get("questions", []) if q["key"] in items]
                if gone:
                    pg["questions"] = [q for q in pg["questions"] if q["key"] not in items]
                    log.append(f"  out of the flow (asked in the {key} block): {', '.join(gone)}")

    for key in COMPOSITES:
        comp = by_key.get(key)
        if not comp or not comp.get("fields"):
            continue
        parts = [f.get("like") or f["key"] for f in comp["fields"]]
        for k in parts:
            part = by_key.get(k)
            if part is None or k == key:
                continue
            if part.get("parent") != key:
                log.append(f"~ {k}: narrower question of {key}" + (f" (was of {part['parent']})" if part.get("parent") else ""))
                part["parent"] = key
        comp.pop("fields", None)
        comp.pop("fields_suggested", None)
        for p in data["platforms"]:
            for q in p["questions"]:
                picked = (q.get("fields") or {}).pop(key, None)
                if picked is None:
                    continue
                if not q["fields"]:
                    q.pop("fields")
                if picked:
                    i = q["src"].index(key) if key in q["src"] else len(q["src"])
                    q["src"] = [*q["src"][:i], *[k for k in picked if k not in q["src"]], *q["src"][i + 1:]]
                    if len(q["src"]) > 1 and not q.get("operation"):
                        q["operation"] = "make-report"
                    q["relation"] = "coarser" if len(q["src"]) > 1 else q.get("relation", "same")
                    log.append(f"~ {p['name']} {q['key']}: {key} → {', '.join(q['src'])}"
                               + (f" ({q['operation']})" if q.get("operation") else ""))

    for p in data["platforms"]:
        for q in p["questions"]:
            for lst, rename in renames.items():
                if lst in (q.get("fields") or {}):
                    q["fields"][lst] = [rename.get(k, k) for k in q["fields"][lst]]
    print("\n".join(log) or "nothing to do")
    errors = gt.validate(data)
    if errors:
        print("\n".join(errors))
        return 1
    if log and not args.dry_run:
        gt.dump(data, args.file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
