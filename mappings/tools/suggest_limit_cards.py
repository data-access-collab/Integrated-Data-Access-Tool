#!/usr/bin/env python3
"""Store the tip cards drafted from the platforms' form limits on the MAIN questions, as suggestions.

    python3 mappings/tools/suggest_limit_cards.py [--file ground_truth.json] [--dry-run]

Until 2026-12-01 the editor and the export made these cards on the fly ("auto"), so they could
not be reviewed. Now each one is an ordinary card with "suggested": true and
"from_limits": "<platform slug>:<question key>": accept, edit or reject it in the editor
(MAIN question → Help). Rejected ones are listed in the MAIN question's
"limit_cards_rejected" and are not added again. Running this again adds only new cards
and never touches existing ones; the editor flags cards whose limits changed since.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_idat  # noqa: E402
import gt  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    log: list[str] = []
    for m in data["main_questions"]:
        have = {c.get("from_limits") for c in m.get("cards", [])} | set(m.get("limit_cards_rejected", []))
        new = [c for c in export_idat.limit_card_drafts(data, m) if c["from_limits"] not in have]
        if new:
            m["cards"] = [*m.get("cards", []), *new]
            log += [f"+ {m['key']}: {c['from_limits']}" for c in new]
    errors = gt.validate(data)
    if errors:
        print("not written, the result is invalid:", *errors, sep="\n  ", file=sys.stderr)
        return 1
    if log and not args.dry_run:
        gt.dump(data, args.file)
    print("\n".join(log) or "nothing new")
    print(f"{len(log)} card(s) {'would be ' if args.dry_run else ''}added")
    return 0


if __name__ == "__main__":
    sys.exit(main())
