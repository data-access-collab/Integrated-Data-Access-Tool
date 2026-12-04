#!/usr/bin/env python3
"""Upgrade mappings/ground_truth.json to version 2: editable groups with help content.

    python3 mappings/tools/upgrade_ground_truth.py [--file ground_truth.json]

Version 2 makes the categories the editor's groups (the wizard sections):
- every group gets an icon and a description (copied from idat's
  dsa40_wizard/sections.py, which they replace), "legacy" (the old QuestionCategory key
  it stands for), and empty "tips" / "cards" (help panel content);
- a group's old "help" text becomes its "description" if it had none;
- MAIN questions get empty "tips" / "cards".

Running it again changes nothing. Stdlib only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

# From idat/dsa40_wizard/sections.py (SECTION_META) at the time groups became editable.
SECTIONS = {
    "contact_details": ("user", "How the platforms can reach you."),
    "collaboration": ("users", "Who else works on the project."),
    "qualifications": ("bookmark", "Your academic background and expertise."),
    "affiliation": ("building", "The research organisation you work for or with."),
    "funding_commercial_interests": ("coins", "Who funds the research, and its independence from commercial interests."),
    "research_project": ("flask", "What you want to find out, and how it relates to systemic risks."),
    "technical": ("wrench", "How you will access and process the data."),
    "requested_data": ("database", "Which data you need, and why."),
    "previous_experience": ("clock", "Earlier data access requests to the platforms."),
    "data_security": ("shield", "How you will keep the data secure."),
    "legal": ("file-text", "Legal basis, consent and terms."),
    "general": ("layout-grid", ""),
}
# Wizard order: "general" (shown as "Other") last.
ORDER = [*(k for k in SECTIONS if k != "general"), "general"]


def upgrade(data: dict) -> list[str]:
    changes = []
    own = {c["key"]: c for c in data.get("categories", [])}
    groups = []
    for key in ORDER + [k for k in own if k not in ORDER]:
        c = own.get(key) or {"key": key, "label": gt.CATEGORY_LABELS.get(key, key)}
        icon, description = SECTIONS.get(key, ("layout-grid", ""))
        if gt.flow(data):  # icon and help moved to the wizard sections (split_flow.py)
            c.setdefault("legacy", [key] if key in gt.CATEGORIES else [])
            groups.append(c)
            continue
        if "icon" not in c:
            c["icon"] = icon
            changes.append(f"group {key}: icon {icon}")
        if "description" not in c:
            c["description"] = c.pop("help", "") or description
            changes.append(f"group {key}: description")
        c.pop("help", None)
        c.setdefault("legacy", [key] if key in gt.CATEGORIES else [])
        c.setdefault("tips", [])
        c.setdefault("cards", [])
        groups.append(c)
    data["categories"] = groups
    for m in data["main_questions"]:
        for f in ("tips", "cards"):
            if f not in m:
                m[f] = []
    if data.get("version", 1) < 2:
        data["version"] = 2
        changes.append("version 2")
    return changes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    args = ap.parse_args()
    data = gt.load(args.file)
    changes = upgrade(data)
    errors = gt.validate(data)
    if errors:
        print("not written, the result is invalid:", *errors, sep="\n  ", file=sys.stderr)
        return 1
    if changes:
        gt.dump(data, args.file)
    print("\n".join(changes) or "already up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
