#!/usr/bin/env python3
"""Separate the research wizard's flow from the editor's groups.

    python3 mappings/tools/split_flow.py [--file ground_truth.json] [--dry-run]

Before, a group was both: the editor's grouping of questions and a wizard section with an
icon, a description, help and pages (MAIN questions carried "page" and "width"). This
builds data["flow"] from the groups as they are (one wizard section per group, same order, label,
icon, description, help and pages; each page lists its questions with their width), then
removes icon, help and pages from the groups and "page"/"width" from the MAIN questions.
A group keeps key, label, old keys and its description (now an editor note).

Does nothing when the file already has a flow.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402


def build_flow(data: dict) -> list[dict]:
    steps = []
    for c in data.get("categories", []):
        pages = [{"title": pg.get("title", ""), "questions": []} for pg in c.get("pages") or [{"title": ""}]]
        for m in data.get("main_questions", []):
            if m.get("category") != c["key"]:
                continue
            n = m["page"] if isinstance(m.get("page"), int) and not isinstance(m.get("page"), bool) else 1
            entry = {"key": m["key"]}
            if m.get("width") in gt.WIDTHS and m["width"] != "full":
                entry["width"] = m["width"]
            pages[min(max(n, 1), len(pages)) - 1]["questions"].append(entry)
        steps.append({"key": c["key"], "label": c.get("label") or c["key"], "icon": c.get("icon") or "layout-grid",
                      "description": c.get("description", ""), "tips": c.get("tips", []), "cards": c.get("cards", []),
                      "pages": pages})
    return steps


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    if data.get("flow"):
        print("already has a flow; nothing to do")
        return 0
    data["flow"] = build_flow(data)
    for c in data.get("categories", []):
        for k in ("icon", "tips", "cards", "pages"):
            c.pop(k, None)
    for m in data.get("main_questions", []):
        m.pop("page", None)
        m.pop("width", None)
    n = sum(len(pg["questions"]) for st in data["flow"] for pg in st["pages"])
    print(f"flow: {len(data['flow'])} sections, {sum(len(st['pages']) for st in data['flow'])} pages, {n} questions")
    errors = gt.validate(data)
    if errors:
        print("\n".join(errors))
        return 1
    if not args.dry_run:
        gt.dump(data, args.file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
