#!/usr/bin/env python3
"""Consent stays on the platform: suggest resolution "on-platform" for the platform questions that ask the
researcher to agree, declare or consent.

    python3 mappings/tools/consent_on_platform.py            # apply to ground_truth.json
    python3 mappings/tools/consent_on_platform.py --dry-run  # only report

A tick in idat is not consent: the platform needs it from the researcher, on its own form, when they apply
(legal-analysis.md §7). So the platform questions mapped only to the MAIN questions legal-consent or
legal-agreement become "on-platform": no answer is exported for them, and legal.json "handover" lists what each
asks, with its documents and passages, for idat to explain. They're marked as suggestions (decided_by
"suggestion", under Issues in the editor); choosing "Mapped" again restores the mapping, as the MAIN source is
kept.

legal-consent and legal-agreement leave the wizard flow (the MAIN questions themselves are kept, so existing
answers aren't lost). Questions that confirm a fact or ask for something other than consent (confirmation-4012,
tech-client-demo-consent) are listed for a decision, not changed.

Each changed question gets "consent_migration": <date>, so a second run changes nothing, and a question you set
back to "Mapped" stays mapped. Standard library only.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import gt

CONSENT_MAIN = {"legal-consent", "legal-agreement"}
FOR_DECISION = {"confirmation-4012", "tech-client-demo-consent"}
NOTE = ("Consent stays on the platform: the researcher ticks this on the platform's own form; idat explains what it "
        "means (Terms step, handover) instead of collecting it.")


def migrate(data: dict, today: str) -> dict:
    rep = {"changed": [], "kept": [], "decide": [], "flow": []}
    for p in data["platforms"]:
        for q in p["questions"]:
            src = set(q.get("src", []))
            where = f"{p['slug']} {q['key']}"
            if src & FOR_DECISION:
                rep["decide"].append(f"{where} ({', '.join(sorted(src & FOR_DECISION))}, {q.get('operation') or 'no operation'})")
            if not src or not src <= CONSENT_MAIN:
                continue
            if q.get("consent_migration"):
                rep["kept"].append(where)
                continue
            if q.get("resolution") != "mapped":
                continue
            q["resolution"] = "on-platform"
            q["decided_by"] = "suggestion"
            q["note"] = f"{q['note']} {NOTE}".strip() if q.get("note") and NOTE not in q["note"] else NOTE
            q["consent_migration"] = today
            rep["changed"].append(f"{where}: {q['text'][:70]}")
    for st in gt.flow(data):
        for page in st.get("pages", []):
            before = [x.get("key") for x in page.get("questions", [])]
            page["questions"] = [x for x in page.get("questions", []) if x.get("key") not in CONSENT_MAIN]
            rep["flow"] += [f"{st['key']}: {k}" for k in before if k in CONSENT_MAIN]
    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    rep = migrate(data, time.strftime("%Y-%m-%d"))
    print(f"{len(rep['changed'])} questions → on-platform (as suggestions); {len(rep['kept'])} migrated before")
    for x in rep["changed"]:
        print(f"  + {x}")
    print(f"removed from the wizard flow: {', '.join(rep['flow']) or 'nothing'}")
    if rep["decide"]:
        print("for a decision (not changed):")
        for x in rep["decide"]:
            print(f"  ? {x}")
    if args.dry_run:
        return 0
    errors = gt.validate(data)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    gt.dump(data, args.file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
