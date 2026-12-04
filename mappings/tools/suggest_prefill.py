#!/usr/bin/env python3
"""Suggest where idat can prefill MAIN answers from the researcher profile or the selected affiliation.

    python3 mappings/tools/suggest_prefill.py [--file ground_truth.json] [--dry-run]

Sets "prefill" with "prefill_suggested": true on the MAIN questions below. Accept or reject each
in the editor (MAIN question → Prefill from); a rejected one is kept in "prefill_rejected" and not
suggested again. Questions that already have a prefill, or were decided in the editor, are left alone.
Sources: the profile fields (data["profile_fields"], edited in the editor's Profile view).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

SUGGESTED = {
    "first-name": "profile.first_name",
    "last-name": "profile.last_name",
    "orcid": "profile.orcid",
    # the verified e-mail of the affiliation applied with, not the sign-in address: a researcher can
    # hold several affiliations, and the platforms check the address against the organisation
    "email-inst": "affiliation.email",
    "org-name": "affiliation.organisation",
    "org-department": "affiliation.unit",
    "org-addr-country": "affiliation.country",
    "org-addr-state": "affiliation.state",
    "org-addr-city": "affiliation.city",
    # the researcher's own location: "Same as institution" (on by default) fills it from the
    # primary affiliation unless the researcher sets it (profile field "same_as")
    "researcher-addr-country": "profile.country",
    "researcher-addr-state": "profile.state",
    "researcher-addr-city": "profile.city",
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    mains = {m["key"]: m for m in data["main_questions"]}
    log: list[str] = []
    for key, src in SUGGESTED.items():
        m = mains.get(key)
        if m is None:
            log.append(f"! no MAIN question {key}, skipped")
        elif not m.get("prefill") and m.get("prefill_rejected") != src:
            m["prefill"], m["prefill_suggested"] = src, True
            log.append(f"+ {key} ← {src}")
    # write the profile fields into the file, so the suggestions refer to fields it lists itself
    data.setdefault("profile_fields", [dict(f) for f in gt.DEFAULT_PROFILE_FIELDS])
    errors = gt.validate(data)
    if errors:
        print("not written, the result is invalid:", *errors, sep="\n  ", file=sys.stderr)
        return 1
    if any(x.startswith("+") for x in log) and not args.dry_run:
        gt.dump(data, args.file)
    print("\n".join(log) or "nothing new")
    return 0


if __name__ == "__main__":
    sys.exit(main())
