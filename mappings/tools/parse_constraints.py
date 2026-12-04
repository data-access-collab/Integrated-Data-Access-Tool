#!/usr/bin/env python3
"""Suggest validation constraints for platform questions from their free-text limits.

    python3 mappings/tools/parse_constraints.py [--file ground_truth.json] [--dry-run]

Reads a platform question's "details", "comments" and "type_raw" (e.g. "max 200 chars",
"mind. 2000 characters, mind. 10 words, max. 4000 characters", "19MB limit",
"Accepted formats: pdf, Maximum 5 files, up to 5MB each") and writes "constraints"
with "constraints_suggested": true, so they show under Issues until accepted in the
editor. Constraints decided in the editor (constraints_suggested false) are never
touched. The matched text is kept in constraints["note"].

Stdlib only. Running it again on unchanged texts changes nothing.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

NUM = r"(\d{1,3}(?:[.,]\d{3})+|\d+)"
CHARS = r"(?:characters?|chars?|zeichen)"
# (rule, pattern); the number is the pattern's first group
RULES = [
    ("max_chars", rf"\bmax(?:imum|\.)?\s*{NUM}\s*{CHARS}"),
    ("max_chars", rf"\(?{NUM}\s*{CHARS}\s*max(?:imum)?\b"),
    ("max_chars", rf"\bup to\s*{NUM}\s*{CHARS}"),
    ("min_chars", rf"\b(?:min(?:imum|\.)?|mind\.?)\s*{NUM}\s*{CHARS}"),
    ("min_chars", rf"\bat least\s*{NUM}\s*{CHARS}"),
    ("max_words", rf"\bmax(?:imum|\.)?\s*{NUM}\s*words?"),
    ("min_words", rf"\b(?:min(?:imum|\.)?|mind\.?|at least)\s*{NUM}\s*words?"),
    ("max_mb", r"(\d+(?:\.\d+)?)\s*MB\b"),
    ("max_files", r"\bmax(?:imum|\.)?\s*(\d+)\s*files?\b"),
    ("max_months", r"\bmax(?:imum|\.)?\s*(\d+)\s*months?\b"),
]
FILE_TYPES = re.compile(r"(?:accepted formats|allowed file types)\s*[:=]\s*([a-z0-9 ,.]+?)(?:,\s*max|$|\n|;)", re.I)
KNOWN_TYPES = {"pdf", "doc", "docx", "png", "jpg", "jpeg", "img", "txt", "mov", "mp4", "csv", "xlsx", "zip"}


def number(raw: str) -> int:
    return int(float(re.sub(r"[.,](?=\d{3}\b)", "", raw).replace(",", ".")))


def parse(q: dict) -> dict:
    """Constraints found in a platform question's texts ({} if none)."""
    text = " ; ".join(x for x in (q.get("details"), q.get("comments"), q.get("type_raw")) if x)
    found: dict = {}
    hits: list[str] = []
    for rule, pattern in RULES:
        for m in re.finditer(pattern, text, re.I):
            value = number(m.group(1)) if rule != "max_mb" else max(1, round(float(m.group(1))))
            # several limits of one kind: keep the strictest
            if rule.startswith("max") and (rule not in found or value < found[rule]):
                found[rule] = value
            elif rule.startswith("min") and (rule not in found or value > found[rule]):
                found[rule] = value
            hits.append(m.group(0).strip(" ()"))
    m = FILE_TYPES.search(text)
    if m:
        types = sorted({t.strip(" .").lower() for t in m.group(1).split(",")} & KNOWN_TYPES)
        if types:
            found["file_types"] = types
            hits.append(m.group(0).strip(" ,;"))
    low = text.lower()
    if "https check" in low:
        found["format"] = "https"
        hits.append("https check")
    elif "validity check" in low and "email" in (q.get("text", "") + low).lower():
        found["format"] = "email"
        hits.append("validity check")
    if q.get("input_type") != "file_upload":
        for k in ("max_mb", "max_files", "file_types"):
            found.pop(k, None)
    if found:
        found["note"] = "; ".join(dict.fromkeys(hits))
    return found


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    changes = []
    for p in data["platforms"]:
        for q in p["questions"]:
            if q.get("constraints") and not q.get("constraints_suggested"):
                continue  # decided in the editor
            found = parse(q)
            if found and found != q.get("constraints"):
                q["constraints"] = found
                q["constraints_suggested"] = True
                changes.append(f"{p['name']} {q['key']}: {', '.join(f'{k}={v}' for k, v in found.items() if k != 'note')}")
    errors = gt.validate(data)
    if errors:
        print("not written, the result is invalid:", *errors, sep="\n  ", file=sys.stderr)
        return 1
    if changes and not args.dry_run:
        gt.dump(data, args.file)
    print("\n".join(changes) or "nothing new")
    print(f"{len(changes)} questions {'would get' if args.dry_run else 'got'} suggested constraints")
    return 0


if __name__ == "__main__":
    sys.exit(main())
