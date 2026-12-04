#!/usr/bin/env python3
"""Set "show_when" on MAIN questions asked only while another one has given values.

    python3 mappings/tools/show_when.py [--file ground_truth.json] [--dry-run]

- Converts the earlier "other" links ({"option", "question"} on a choice) into
  "show_when": {"question": <choice>, "values": [<option>]} on the text question, and moves
  the text question directly after its choice.
- Suggests the follow-ups below ("show_when_suggested": true). They come from the platforms'
  own conditions (e.g. TikTok and Meta ask collab-list only when collab-binary is Yes); the
  conditions that are platform quirks rather than follow-ups (e.g. Google's per-service
  questions) are left out. Accept or reject each in the editor (MAIN question → Show only
  when); a rejected one is kept in "show_when_rejected" and not suggested again.

Questions that already have a rule are left alone. Running it again changes nothing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

SUGGESTED = {  # dependent: (question, values)
    "collab-list": ("collab-binary", ["Yes"]),
    "collab-lead": ("collab-binary", ["Yes"]),
    "collab-share": ("collab-share-binary", ["Yes"]),
    "funding-sources": ("funding-binary", ["Yes"]),
    "commercial-interests-text": ("commercial-interests-binary", ["No"]),
    "prev-application-text": ("prev-application", ["Yes"]),
    "tech-client-project-ids": ("tech-client-projects-binary", ["Yes"]),
}


def place_after(data: dict, dependent: dict, question: dict) -> None:
    """Right after the question it depends on: in main_questions, and on the same wizard page
    if that question is in the flow."""
    mains = data["main_questions"]
    mains.remove(dependent)
    mains.insert(mains.index(question) + 1, dependent)
    dependent["category"] = question["category"]
    pages = [pg for st in gt.flow(data) for pg in st.get("pages", [])]
    target = next((pg for pg in pages if any(q["key"] == question["key"] for q in pg.get("questions", []))), None)
    if target is None:
        return
    for pg in pages:
        pg["questions"] = [q for q in pg.get("questions", []) if q["key"] != dependent["key"]]
    at = [q["key"] for q in target["questions"]].index(question["key"]) + 1
    target["questions"].insert(at, {"key": dependent["key"]})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    mains = data["main_questions"]
    by_key = {m["key"]: m for m in mains}
    log: list[str] = []
    notes: list[str] = []
    for m in list(mains):
        other = m.pop("other", None)
        if not other:
            continue
        text = by_key.get(other["question"])
        if text is None:
            notes.append(f"  {m['key']}: other link to missing {other['question']!r} dropped")
            continue
        text["show_when"] = {"question": m["key"], "values": [other["option"]]}
        place_after(data, text, m)
        log.append(f"~ {text['key']}: shown when {m['key']} is {other['option']!r} (was an \"other\" link)")
    for key, (question, values) in SUGGESTED.items():
        dep, ctrl = by_key.get(key), by_key.get(question)
        if dep is None or ctrl is None:
            notes.append(f"  {key} ← {question}: a MAIN question is missing, skipped")
        elif dep.get("show_when") or dep.get("show_when_rejected") == question:
            continue
        elif not set(values) <= set(ctrl.get("options", [])):
            notes.append(f"  {key} ← {question}: {values} are not options of {question}, skipped")
        else:
            dep["show_when"], dep["show_when_suggested"] = {"question": question, "values": values}, True
            log.append(f"+ {key}: shown when {question} is {' or '.join(values)} (suggestion)")
    errors = gt.validate(data)
    if errors:
        print("not written, the result is invalid:", *errors, sep="\n  ", file=sys.stderr)
        return 1
    print("\n".join(log) or "nothing to change", *notes, sep="\n")
    if not args.dry_run and log:
        gt.dump(data, args.file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
