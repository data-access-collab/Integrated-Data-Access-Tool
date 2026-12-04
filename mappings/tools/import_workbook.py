#!/usr/bin/env python3
"""Import the combined forms workbook into mappings/ground_truth.json.

    python3 mappings/tools/import_workbook.py mappings/Forms_combined_261112.xlsx
    python3 mappings/tools/import_workbook.py <newer.xlsx> --merge

Without --merge the ground-truth file is created from scratch (refuses to overwrite
an existing file unless --force). With --merge, decisions already taken in the
editor (resolution, src, operation, conditions, review, note, ORDA alignment and
edited MAIN questions) are kept; only descriptive fields are refreshed and new
rows are added. Differences are printed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gt  # noqa: E402
from xlsx import read_workbook  # noqa: E402

MAIN_SHEET = "MAIN_REFORM"
OPS_SHEET = "OPERATIONS_REFORM"

CATEGORY_MAP = {
    "contact details": "contact_details",
    "researcher": "contact_details",
    "collaboration": "collaboration",
    "qualifications": "qualifications",
    "affiliation": "affiliation",
    "funding / commercial interests": "funding_commercial_interests",
    "funding": "funding_commercial_interests",
    "research project": "research_project",
    "technical": "technical",
    "requested data": "requested_data",
    "previous experience": "previous_experience",
    "data security": "data_security",
    "legal": "legal",
    "publication": "research_project",
}
TYPE_MAP = {
    "free form": "text",
    "selection": "selection",
    "multi-select": "multi_select",
    "file upload": "file_upload",
    "date-select": "date_select",
}
# Platform sheet name -> slug. The idat fixture files use these slugs.
SLUG_OVERRIDES = {"X.com": "x", "DSA_Access Portal": "dsa-access-portal", "Robolox": "roblox"}
GENERATED_ID_PREFIX = {"DSA_Access Portal": "AP"}

DECISION_FIELDS = ("resolution", "src", "operation", "conditions", "relation", "review", "note")
MAIN_FIELDS = ("text", "category", "input_type", "options", "granularity", "help", "comments")
# Set in the editor only, so a re-import always keeps them: what a platform question takes from a
# list ("list": items, mode, min, max; e.g. collab-list) and what a legal question asks people to agree to.
ITEM_FIELDS = ("list", "consents", "constraints", "constraints_suggested",
               "live_key", "live_key_suggested")
# Art. 40(4) applications go through the DSA Data Access Portal (one form);
# every platform's own form is an Art. 40(12) public-data application.
ROUTES = {"DSA_Access Portal": "art40-4"}
# Workbook conditions that name a question by a nickname instead of its id.
CONDITION_ALIASES = {"Google": {"service": "G1", "partners": "G16", "dataSec": "G29"}}


def slugify(name: str) -> str:
    if name in SLUG_OVERRIDES:
        return SLUG_OVERRIDES[name]
    return re.sub(r"[^a-z0-9]+", "-", name.lower().removesuffix(".com")).strip("-")


def clean(value: str | None) -> str:
    return (value or "").strip()


def split_list(value: str | None) -> list[str]:
    """Options separated by ';' or new lines. A single comma-separated line is split on
    commas only when every part is short and plain (no brackets), since some options
    contain commas themselves."""
    parts = [s.strip().rstrip(",").strip() for s in re.split(r"[;\n]+", value or "")]
    parts = [s for s in parts if s]
    if len(parts) == 1 and "," in parts[0] and not re.search(r"[()\[\]]", parts[0]):
        pieces = [x.strip() for x in parts[0].split(",") if x.strip()]
        if len(pieces) > 1 and all(len(x) <= 40 for x in pieces):
            return pieces
    return parts


def category(label: str | None) -> str:
    return CATEGORY_MAP.get(clean(label).lower(), "general")


def input_type(label: str | None) -> str:
    return TYPE_MAP.get(clean(label).lower(), "text")


def required(value: str | None) -> bool | None:
    v = clean(value).lower()
    if v in ("1", "true", "yes"):
        return True
    if v in ("0", "false", "no"):
        return False
    return None  # N/A or empty


COND_RE = re.compile(r"^\s*([\w-]+)\s*(==|!=)\s*(.+?)\s*$")


def parse_condition(raw: str, known_keys: set[str], aliases: dict[str, str] | None = None) -> list[dict]:
    """Parse 'if T2 == X AND T3 != Y' into idat Condition dicts.

    Returns [] when the expression cannot be represented exactly by idat's
    AND-only, single-value conditions (OR, value lists, free text, unknown ids);
    the raw text is kept for manual resolution in the editor.
    """
    text = re.sub(r"^\s*if\s+", "", raw.strip(), flags=re.IGNORECASE)
    if not text or re.search(r"\bOR\b|\|\|", text):
        return []
    result = []
    for part in re.split(r"\s*(?:&&|\bAND\b|;)\s*", text):
        if not part:
            continue
        m = COND_RE.match(part)
        qid = (aliases or {}).get(m.group(1), m.group(1)) if m else None
        if not m or qid not in known_keys:
            return []
        result.append({
            "question_id": qid,
            "operator": "eq" if m.group(2) == "==" else "neq",
            "value": m.group(3),
        })
    return result


def import_main(rows: list[list[str | None]], seed_types: dict[str, str]) -> list[dict]:
    header_idx = next(i for i, r in enumerate(rows) if r and r[0] == "ORDA_Mapping")
    header = rows[header_idx]
    col = {name: header.index(name) for name in header if name}

    def get(row, name):
        i = col.get(name)
        return row[i] if i is not None and i < len(row) else None

    out = []
    for row in rows[header_idx + 1:]:
        key = clean(get(row, "Shorthand"))
        if not key:
            continue  # sub-header rows such as "platform"
        itype = input_type(get(row, "Type"))
        if seed_types.get(key) == "iso-3166-1":
            itype = "iso-3166-1"  # idat-specific refinement of the workbook type
        granularity = clean(get(row, "Granularity")).lower().replace(" ", "-") or "general"
        orda_path = clean(get(row, "ORDA_Mapping"))
        out.append({
            "key": key,
            "text": clean(get(row, "Question_EN")),
            "category": category(get(row, "Category")),
            "input_type": itype,
            "options": split_list(get(row, "Options")),
            "granularity": granularity if granularity in gt.GRANULARITIES else "general",
            "help": clean(get(row, "Help")),
            "comments": clean(get(row, "Comments")),
            "orda": {"term": None, "match": "none", "path": "", "workbook": orda_path,
                     "proposed": "", "suggested": False},
            "parent": "",
            "checklist": [],
            "origin": "workbook",
            "status": "draft",
        })
    return out


def import_operations(rows: list[list[str | None]], implemented: list[str]) -> list[dict]:
    out = []
    for row in rows[1:]:
        key = clean(row[0] if row else None)
        if not key:
            continue
        out.append({
            "key": key,
            "description": clean(row[1] if len(row) > 1 else None),
            "inputs": [],  # named inputs and platforms are set in the editor
            "platforms": [],
            "implemented": key in implemented,
        })
    return out


def import_platform(name: str, rows: list[list[str | None]]) -> dict | None:
    header_idx = next((i for i, r in enumerate(rows) if r and r[0] == "id"), None)
    if header_idx is None:
        return None
    header = rows[header_idx]
    col = {n: header.index(n) for n in header if n}

    def get(row, field):
        i = col.get(field)
        return row[i] if i is not None and i < len(row) else None

    meta: dict[str, str] = {}
    for row in rows[:header_idx]:
        cells = [c for c in row if c]
        if len(row) > 1 and row[1] and len(row) > 2:
            meta[row[1].strip()] = clean(row[2])
        elif len(cells) == 1 and cells[0].startswith("http"):
            meta.setdefault("Link to Form", cells[0])

    prefix = GENERATED_ID_PREFIX.get(name)
    questions: list[dict] = []
    section = ""
    for row in rows[header_idx + 1:]:
        qid = clean(row[0] if row else None)
        text = clean(get(row, "Question"))
        qtype = clean(get(row, "Type"))
        if not text:
            continue
        if not qid and not qtype:
            section = text  # section heading row
            continue
        if not qid:
            qid = f"{prefix or 'Q'}{len(questions) + 1}"
        src = [s.strip() for s in re.split(r"[,;\n]+", get(row, "MAIN_Question") or "") if s.strip()]
        questions.append({
            "key": qid,
            "section": section,
            "text": text,
            "input_type": input_type(qtype) if qtype != "?" else "text",
            "type_raw": qtype,
            "category": category(get(row, "Classification")),
            "required": required(get(row, "Required")),
            "options": split_list(get(row, "Options")),
            "details": clean(get(row, "Details")),
            "comments": clean(get(row, "Comments")),
            "linked_docs": clean(get(row, "LinkedDocs")),
            "condition_raw": clean(get(row, "Condition")),
            "conditions": [],
            "resolution": "mapped" if src else "open",
            "src": src,
            "operation": clean(get(row, "Operation")) or None,
            # granularity of the platform question relative to its MAIN source(s):
            # same, coarser (answer composed from several / narrower MAIN answers),
            # finer (asks more detail than the MAIN question covers)
            "relation": "coarser" if len(src) > 1 else "same",
            "review": "todo",
            "note": "",
            "decided_by": "workbook",
        })
    if not questions:
        return None
    known = {q["key"] for q in questions}
    for q in questions:
        if q["condition_raw"]:
            q["conditions"] = parse_condition(q["condition_raw"], known, CONDITION_ALIASES.get(name))
    slug = slugify(name)
    return {
        "slug": slug,
        "name": name,
        "route": ROUTES.get(name, "art40-12"),
        "idat_fixture": slug if (gt.VLOPSE_FIXTURES / f"{slug}.json").exists() else None,
        "info_url": meta.get("Platform Information", ""),
        "form_url": meta.get("Link to Form", ""),
        "account_required": required(meta.get("Account Required")),
        "modality": meta.get("Modality", "").lower(),
        "comments": meta.get("Comments", ""),
        "questions": questions,
    }


def build(workbook: Path) -> dict:
    sheets = read_workbook(workbook)
    seed_types = {}
    if gt.DSA_SEED.exists():
        seed_types = {e["id"]: e["type"] for e in json.loads(gt.DSA_SEED.read_text())}
    platforms = []
    skipped = []
    for name, rows in sheets.items():
        if name in (MAIN_SHEET, OPS_SHEET):
            continue
        p = import_platform(name, rows)
        (platforms.append(p) if p else skipped.append(name))
    data = {
        "version": 1,
        "source": workbook.name,
        "operations": import_operations(sheets[OPS_SHEET], gt.implemented_operations()),
        "main_questions": import_main(sheets[MAIN_SHEET], seed_types),
        "platforms": platforms,
    }
    print(f"skipped sheets without questions: {', '.join(skipped) or '-'}")
    return data


def merge(old: dict, new: dict) -> list[str]:
    """Merge *new* (fresh import) into *old* in place, keeping decisions. Returns a report."""
    report = []
    old["source"] = new["source"]
    old_ops = {o["key"]: o for o in old["operations"]}
    # operations renamed in the editor keep their old keys as aliases: map the workbook's keys to them
    alias = {a: o["key"] for o in old["operations"] for a in o.get("aliases", [])}
    for o in new["operations"]:
        o["key"] = alias.get(o["key"], o["key"])
    for p in new["platforms"]:
        for q in p["questions"]:
            if q.get("operation") in alias:
                q["operation"] = alias[q["operation"]]
    for o in new["operations"]:
        if o["key"] not in old_ops:
            old["operations"].append(o)
            report.append(f"+ operation {o['key']}")
        else:
            old_ops[o["key"]]["implemented"] = o["implemented"]
    old_main = {m["key"]: m for m in old["main_questions"]}
    for m in new["main_questions"]:
        cur = old_main.get(m["key"])
        if cur is None:
            old["main_questions"].append(m)
            report.append(f"+ MAIN {m['key']}")
        else:
            for f in ("parent", "checklist"):
                cur.setdefault(f, m[f])
            # cur's own "card", "like" and "link_people" are never touched: the workbook has none
            # edited in the editor (or final): the editor version wins over the workbook
            if cur.get("origin") == "workbook" and cur.get("status") != "final" and not cur.get("edited"):
                changed = [f for f in MAIN_FIELDS if cur.get(f) != m[f]]
                for f in changed:
                    cur[f] = m[f]
                if changed:
                    report.append(f"~ MAIN {m['key']}: {', '.join(changed)} updated")
    old_platforms = {p["slug"]: p for p in old["platforms"]}
    for p in new["platforms"]:
        cur = old_platforms.get(p["slug"])
        if cur is None:
            old["platforms"].append(p)
            report.append(f"+ platform {p['name']} ({len(p['questions'])} questions)")
            continue
        for field in ("route", "info_url", "form_url", "account_required", "modality", "comments"):
            cur[field] = p[field]
        if cur.get("updated_from"):
            # corrected from another source (update_platform_csv.py, e.g. the live form): the workbook is older
            report.append(f"= {p['name']}: questions kept (updated from {cur['updated_from']}, not from the workbook)")
            continue
        # match by the key in the workbook (a question renumbered in the editor keeps it as workbook_key);
        # questions added in the editor are not in the workbook: matched by text if the workbook has them now
        added = [q for q in cur["questions"] if q.get("origin") == "editor"]
        cur_q = {q.get("workbook_key", q["key"]): q for q in cur["questions"] if q.get("origin") != "editor"}
        by_text = {norm(q["text"]): q for q in added if q.get("text")}
        renumbered = bool(added) or any("workbook_key" in q for q in cur["questions"])
        counterpart: dict[int, dict] = {}  # id(question in the file) -> its question after the merge
        wb_space: set[int] = set()  # questions whose conditions use workbook keys
        wb_key: dict[int, str] = {}
        merged = []
        for q in p["questions"]:
            prev = cur_q.pop(q["key"], None)
            if prev is None and norm(q["text"]) in by_text:
                prev = by_text.pop(norm(q["text"]))
                added.remove(prev)
                report.append(f"= {p['name']} {q['key']}: the question added in the editor as {prev['key']} is now in the workbook")
            wb_key[id(q)] = q["key"]
            label = q["key"] if prev is None or prev["key"] == q["key"] else f"{prev['key']} (workbook {q['key']})"
            if prev is not None:
                counterpart[id(prev)] = q
            if prev is None:
                wb_space.add(id(q))
                report.append(f"+ {p['name']} {label}: {q['text'][:60]}")
            else:
                if prev["text"] != q["text"]:
                    report.append(f"~ {p['name']} {label}: question text changed")
                # per-item fields exist only in the editor: always keep them
                for field in ITEM_FIELDS:
                    if field in prev:
                        q[field] = prev[field]
                untouched = prev.get("decided_by", "workbook") == "workbook" and prev.get("review") != "done"
                differs = (prev["src"], prev["operation"], prev["resolution"], prev["conditions"]) != (
                    q["src"], q["operation"], q["resolution"], q["conditions"])
                if untouched:
                    wb_space.add(id(q))
                    # nobody decided on it in the editor: the workbook is the source
                    if differs:
                        report.append(f"~ {p['name']} {label}: mapping updated from workbook -> {q['src'] or q['resolution']}")
                    q["note"] = prev.get("note", "")
                    if prev.get("relation") and prev["relation"] != ("coarser" if len(prev["src"]) > 1 else "same"):
                        q["relation"] = prev["relation"]
                else:
                    if differs:
                        report.append(
                            f"! {p['name']} {label}: workbook maps {q['src']} ({q['operation']}), "
                            f"kept editor decision {prev['src']} ({prev['operation']})"
                        )
                    for field in DECISION_FIELDS:
                        q[field] = prev.get(field, q[field])
                    q["decided_by"] = prev.get("decided_by") if prev.get("decided_by") not in (None, "workbook") else "editor"
            merged.append(q)
        for gone in cur_q.values():
            gone["note"] = (gone.get("note", "") + " [removed from workbook]").strip()
            merged.append(gone)
            report.append(f"- {p['name']} {gone['key']} no longer in workbook (kept, noted)")
        if renumbered:
            merged = renumber_merged(old, cur, merged, added, counterpart, wb_space, wb_key, report)
        cur["questions"] = merged
    # the workbook still uses the old category keys: map them to the editor's groups
    groups = gt.legacy_categories(old)
    for m in old["main_questions"]:
        m["category"] = groups.get(m["category"], m["category"])
    for p in old["platforms"]:
        for q in p["questions"]:
            q["category"] = groups.get(q["category"], q["category"])
    return report


def norm(text: str) -> str:
    return " ".join((text or "").lower().split())


def renumber_merged(data: dict, cur: dict, merged: list[dict], added: list[dict], counterpart: dict[int, dict],
                    wb_space: set[int], wb_key: dict[int, str], report: list[str]) -> list[dict]:
    """The platform had questions added or renumbered in the editor: put the added ones back after the question
    they followed, number all by position again and point every condition at its question's new key."""
    for q in cur["questions"]:
        counterpart.setdefault(id(q), q)  # kept as they are: questions gone from the workbook, added ones
    old_order = cur["questions"]
    def at(x: dict) -> int | None:  # position by identity (questions are dicts: == compares their content)
        return next((i for i, y in enumerate(merged) if y is x), None)

    for q in added:
        i = next(j for j, y in enumerate(old_order) if y is q)
        before = next((at(counterpart[id(x)]) for x in reversed(old_order[:i]) if at(counterpart[id(x)]) is not None), None)
        merged.insert(before + 1 if before is not None else 0, q)
    by_wb = {wb_key[id(q)]: q for q in merged if id(q) in wb_key}
    by_cur = {x["key"]: counterpart[id(x)] for x in old_order}
    targets = [(c, (by_wb if id(q) in wb_space else by_cur).get(c.get("question_id")))
               for q in merged for c in q.get("conditions", [])]
    prefix = gt.platform_key_prefix(cur)
    cur_map: dict[str, str] = {}
    for i, q in enumerate(merged, 1):
        key = f"{prefix}{i}"
        for x in old_order:
            if counterpart[id(x)] is q and x["key"] != key:
                cur_map[x["key"]] = key
        workbook = wb_key.get(id(q), q.get("workbook_key"))
        q["key"] = key
        if workbook and workbook != key and q.get("origin") != "editor":
            q["workbook_key"] = workbook
        else:
            q.pop("workbook_key", None)
    for c, target in targets:
        if target is not None:
            c["question_id"] = target["key"]
    gt.update_limit_refs(data, cur["slug"], cur_map)
    if cur_map:
        report.append(f"~ {cur['name']}: renumbered ({len(cur_map)} keys changed)")
    return merged


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workbook", type=Path)
    ap.add_argument("--out", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--merge", action="store_true", help="merge into the existing file")
    ap.add_argument("--force", action="store_true", help="overwrite an existing file")
    args = ap.parse_args()

    new = build(args.workbook)
    if args.merge and args.out.exists():
        data = gt.load(args.out)
        report = merge(data, new)
        print("\n".join(report) or "no changes")
    elif args.out.exists() and not args.force:
        print(f"{args.out} exists: use --merge to keep decisions or --force to replace", file=sys.stderr)
        return 1
    else:
        data = new

    errors = gt.validate(data)
    gt.dump(data, args.out)
    qs = [q for p in data["platforms"] for q in p["questions"]]
    print(
        f"wrote {args.out}: {len(data['main_questions'])} MAIN questions, "
        f"{len(data['operations'])} operations, {len(data['platforms'])} platforms, "
        f"{len(qs)} platform questions ({sum(q['resolution'] == 'open' for q in qs)} open)"
    )
    if errors:
        print(f"{len(errors)} validation errors (fix in the editor):", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
