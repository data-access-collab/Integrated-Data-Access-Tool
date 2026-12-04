#!/usr/bin/env python3
"""Update a form's platform questions from a corrected questions CSV (the export's forms/<slug>-questions.csv,
edited, e.g. after checking the live form).

    python3 mappings/tools/update_platform_csv.py <file.csv> --platform google [--source "live form 2026-12-02"]
        [--file ground_truth.json] [--dry-run]

The CSV is the truth for the questions it lists, in its order and with its keys (suffixes like G24a stay):
text, type, required, options, details, which of the form's platforms ask it (x per platform column; "= …"
marks the service question), the form's condition, resolution ("unmapped" = open), MAIN questions,
operation and note.

- A listed question keeps everything the CSV has no column for (limits, consents, per-item attributes,
  "when not asked" overrides, review).
- Questions asked for none of the form's platforms (services: []) were not exported, so a CSV row with
  their key is a different question: they are kept at the end under the next free keys.
- Other questions missing from the CSV are removed (reported).
- Conditions: parts on the service question become the platforms that ask it; "Gx == v" / "Gx != v" joined
  by AND become structured conditions; anything else (e.g. "includes") stays text only (reported).
- An unknown operation that differs from an existing one by a typo fix (GOOGLE-make-org-tyoe →
  GOOGLE-make-org-type) renames it, the old key kept as an alias.
- The platform is marked "updated_from": a workbook re-import (import_workbook.py --merge) leaves its
  questions alone from then on.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402
from import_workbook import input_type  # noqa: E402

RESOLUTIONS = {"unmapped": "open", "open": "open", "mapped": "mapped", "not-needed": "not-needed",
               "not needed": "not-needed", "platform-specific": "platform-specific"}
def split_list(text: str, sep: str) -> list[str]:
    return [x.strip() for x in (text or "").split(sep) if x.strip()]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", type=Path)
    ap.add_argument("--platform", required=True)
    ap.add_argument("--source", default="", help='where the corrections come from, e.g. "live form 2026-12-02"')
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    p = next((x for x in data["platforms"] if x["slug"] == args.platform), None)
    if p is None:
        print(f"no platform {args.platform!r}")
        return 1
    rows = list(csv.DictReader(args.csv.open(encoding="utf-8")))
    svcs = gt.services(p)
    sq = p.get("service_question")
    cur = {q["key"]: q for q in p["questions"]}
    listed = [r["Key"] for r in rows]
    log: list[str] = []
    rename: dict[str, str] = {}

    # questions asked for none of the platforms were not exported: keep them under free keys at the end
    unlisted = [q for q in p["questions"] if q.get("services") == [] and q["key"] in listed]
    prefix = gt.platform_key_prefix(p)
    numbers = [int(m.group(2)) for k in [*listed, *cur] if (m := gt.PLATFORM_KEY_RE.match(k))]
    nxt = max(numbers, default=0) + 1
    kept_tail = [q for q in p["questions"] if q.get("services") == [] and q["key"] not in listed]
    for q in unlisted:
        new = f"{prefix}{nxt}"
        nxt += 1
        log.append(f"~ {q['key']} → {new}: {q['text'][:60]} (asked for none of {', '.join(s['name'] for s in svcs)}; "
                   f"the CSV's {q['key']} is another question)")
        rename[q["key"]] = new
        q["key"] = new
        kept_tail.append(q)
    cur = {q["key"]: q for q in p["questions"] if q not in unlisted}

    ops = {o["key"]: o for o in data["operations"]}
    questions = []
    prev = None
    for r in rows:
        key = r["Key"].strip()
        q = cur.get(key)
        new = q is None
        if new:
            near = prev or (p["questions"][0] if p["questions"] else {})
            q = {"key": key, "section": near.get("section", ""), "category": near.get("category", "general"),
                 "comments": "", "linked_docs": "", "relation": "same", "review": "todo", "note": "",
                 "decided_by": "editor", "conditions": []}
            log.append(f"+ {key}: {r['Question'][:70]}")
        before = {k: q.get(k) for k in ("text", "input_type", "type_raw", "required", "options", "details", "services",
                                        "condition_raw", "conditions", "resolution", "src", "operation", "note")}
        q["text"] = r["Question"].strip()
        q["type_raw"] = r["Type"].strip()
        q["input_type"] = input_type(r["Type"])
        q["required"] = {"yes": True, "no": False}.get(r["Required"].strip().lower())
        q["options"] = split_list(r["Options"], " | ")
        q["details"] = r["Details"].strip()
        marks = {s["key"]: r.get(s["name"], "").strip() for s in svcs}
        if len(svcs) > 1 and key != sq:
            asked = [k for k, v in marks.items() if v]
            if len(asked) == len(svcs):
                q.pop("services", None)
            else:
                q["services"] = asked
        if sq and key == sq:
            for s in svcs:
                v = marks[s["key"]].lstrip("= ").strip()
                if v and v != s.get("option"):
                    log.append(f"~ service {s['key']}: {sq} answer {s.get('option')!r} → {v!r}")
                    s["option"] = v
        q["condition_raw"] = r["Form condition"].strip()
        conds, ok = gt.parse_condition(q["condition_raw"], sq)
        q["conditions"] = conds
        if not ok:
            log.append(f"  {key}: condition {q['condition_raw']!r} kept as text only (not structured)")
        res = r["Resolution"].strip().lower()
        q["resolution"] = RESOLUTIONS.get(res, q.get("resolution") or "open")
        q["src"] = split_list(r["MAIN questions"], ",")
        op = r["Operation"].strip() or None
        if op and op not in ops:
            close = difflib.get_close_matches(op, list(ops), n=1, cutoff=0.9)
            if close:
                old = ops.pop(close[0])
                old["aliases"] = sorted({*old.get("aliases", []), old["key"]} - {op})
                old["key"] = op
                ops[op] = old
                for x in data["platforms"]:
                    for y in x["questions"]:
                        if y.get("operation") == close[0]:
                            y["operation"] = op
                log.append(f"~ operation {close[0]} → {op} (old key kept as alias)")
            else:
                log.append(f"! {key}: unknown operation {op!r}")
        q["operation"] = op
        q["note"] = r["Note"].strip()
        after = {k: q.get(k) for k in before}
        changed = [k for k in before if before[k] != after[k] and not (k == "type_raw")]
        if not new and changed:
            log.append(f"~ {key}: {', '.join(changed)}")
            if {"resolution", "src", "operation", "conditions"} & set(changed):
                q["decided_by"] = "editor"
        questions.append(q)
        prev = q
    removed = [q for k, q in cur.items() if k not in listed and q.get("services") != []]
    for q in removed:
        log.append(f"- {q['key']}: {q['text'][:70]} (not in the CSV)")
    # a removed question replaced by suffixed ones (G24 → G24a …): references follow the first of them
    for q in removed:
        repl = next((k for k in listed if re.fullmatch(rf"{re.escape(q['key'])}[a-z]", k)), None)
        if repl:
            rename[q["key"]] = repl
    p["questions"] = questions + kept_tail
    p["updated_from"] = args.source or args.csv.name
    gt.update_limit_refs(data, p["slug"], rename)
    keys = {q["key"] for q in p["questions"]}
    for q in p["questions"]:
        for c in q.get("conditions", []):
            if c["question_id"] not in keys:
                log.append(f"! {q['key']}: condition on unknown question {c['question_id']}")
    print("\n".join(log) or "no changes")
    errors = gt.validate(data)
    if errors:
        print("\n".join(errors))
        return 1
    if not args.dry_run:
        gt.dump(data, args.file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
