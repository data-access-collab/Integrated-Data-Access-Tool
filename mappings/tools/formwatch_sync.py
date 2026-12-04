#!/usr/bin/env python3
"""Compare the platform questions in ground_truth.json with what formwatch saw on the live forms.

    python3 mappings/tools/formwatch_sync.py [--snapshots ../formwatch/data/snapshots] [-p google,x]
        [--link] [--apply-limits] [--write-csv DIR] [--file ground_truth.json] [--dry-run]

formwatch (https://github.com/data-access-collab/formwatch, cloned next to idat) captures every form
daily into data/snapshots/<id>.json. Its ids are the mapper's slugs; an info page names its platform in
"mapper_slug". This tool reads those snapshots (status "ok" only) and, per platform:

- matches each live field to a platform question: first by the question's "live_key" (a link stored
  earlier), then by similar text, a compatible type and shared options (one to one, best first);
- writes a drift report to mappings/live/<slug>.md and all findings to mappings/live/live.json (the editor
  shows them under Issues): live fields with no question, questions not seen on the live form, and for
  matched pairs differences in text, required, options, type and character limit, plus the live form's
  conditions next to the question's (for information only).

Without options it only reports. It changes ground_truth.json only with:
  --link          store the matches as suggested links (live_key, live_key_suggested: true; accept them in
                  the editor). A confirmed link whose field is gone is replaced by the new match, again as
                  a suggestion.
  --apply-limits  a live maxlength becomes a suggested constraints.max_chars (constraints_suggested: true).
                  Constraints decided in the editor are never touched (same rule as parse_constraints.py).
  --write-csv DIR writes <slug>-questions.csv in the format of export/forms/ for review: the questions'
                  keys and decisions stay, text, required and options come from the live form, new live
                  fields get suffix keys (G24a) and resolution "unmapped", and questions not seen get a
                  note starting with CHECK. Apply it with update_platform_csv.py after reviewing it.

Stdlib only. Running it again on the same snapshots changes nothing.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import difflib
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402
from export_idat import form_questions_csv  # noqa: E402
from import_workbook import TYPE_MAP  # noqa: E402

DEFAULT_SNAPSHOTS = gt.ROOT.parent / "formwatch" / "data" / "snapshots"
DEFAULT_OUT = gt.ROOT / "mappings" / "live"
THRESHOLD = 0.6
# formwatch field type -> the workbook's type label (import_workbook.TYPE_MAP turns it into input_type)
LIVE_TYPE = {
    "text": "free form", "textarea": "free form", "email": "free form", "url": "free form", "tel": "free form",
    "number": "free form", "single-select": "selection", "dropdown": "selection", "select": "selection",
    "checkbox": "selection", "multi-select": "multi-select", "file": "file upload", "date": "date-select",
}
CHOICE_INPUTS = {"selection", "multi_select"}
LIVE_NOTE_RE = re.compile(r"(;\s*)?live form [\d-]+: maxlength \d+")


def same_url(a: str, b: str) -> bool:
    """Equal apart from a trailing slash and language parameters (formwatch adds ?hl=en)."""
    def key(u: str) -> tuple:
        s = urlsplit(u.strip())
        query = urlencode(sorted((k, v) for k, v in parse_qsl(s.query) if k.lower() not in {"hl", "lang", "locale"}))
        return s.scheme, s.netloc.lower(), s.path.rstrip("/"), query
    return key(a) == key(b)


def norm(text: str | None) -> str:
    t = (text or "").lower().replace("*", " ")
    t = re.sub(r"\((required|optional)\)", " ", t)
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def same_text(q: dict, f: dict) -> bool:
    """The question's text is the live field's label, hint, label + hint or label + section (≥ 0.95 alike)."""
    a = norm(q.get("text"))
    label, hint, section = norm(f.get("question")), norm(f.get("hint")), norm(f.get("section"))
    cands = [label, hint, f"{label} {hint}".strip(), f"{label} {section}".strip()]
    if any(c and difflib.SequenceMatcher(None, a, c).ratio() >= 0.95 for c in cands):
        return True
    # "City (where research will be conducted)": the label plus a part of its section heading
    rest = a[len(label):].strip() if label and a.startswith(label) else ""
    return bool(rest and section and rest in section)


def option_list(q: dict) -> bool:
    """The question lists real options, not a placeholder such as "[Global Countries]" or "all countries"."""
    opts = q.get("options") or []
    placeholder = all(re.fullmatch(r"\[.*\]", o.strip()) for o in opts) or (
        len(opts) == 1 and re.search(r"\bcountr(y|ies)\b", opts[0], re.I))
    return q.get("input_type") in CHOICE_INPUTS and bool(opts) and not placeholder


def live_input(f: dict) -> str:
    return TYPE_MAP.get(LIVE_TYPE.get(f["type"], "free form"), "text")


def text_score(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    s = difflib.SequenceMatcher(None, a, b).ratio()
    if min(len(a), len(b)) >= 12 and (a in b or b in a):
        s = max(s, 0.85)
    return s


def score(q: dict, f: dict, pos: float = 0.0) -> float:
    """Similarity of a platform question and a live field. The live side is tried as its label, its hint
    (placeholder or description: Pinterest's long question text), and its label with the section heading
    (two "City" fields in different sections). pos is how far apart the two are in their forms (0…1): a
    small bonus for nearby ones breaks ties between equal labels. Not capped, so ties stay ordered."""
    a = norm(q.get("text"))
    label, hint, section = norm(f.get("question")), norm(f.get("hint")), norm(f.get("section"))
    s = max(text_score(a, label), text_score(a, hint), text_score(a, f"{label} {hint}".strip()),
            text_score(a, f"{label} {section}".strip()) if section else 0.0)
    if s == 0.0:
        return 0.0
    s += 0.05 if live_input(f) == q.get("input_type") else -0.15
    qo, fo = {norm(o) for o in q.get("options") or []}, {norm(o) for o in f.get("options") or []}
    if qo and fo:
        s += 0.15 * len(qo & fo) / len(qo | fo)
    return s + 0.04 * (1 - pos)


def match(p: dict, fields: dict) -> dict[str, tuple[str, float, bool]]:
    """question key -> (live key, score, already linked)."""
    out: dict[str, tuple[str, float, bool]] = {}
    used: set[str] = set()
    for q in p["questions"]:
        lk = q.get("live_key")
        if lk in fields and lk not in used:
            out[q["key"]] = (lk, 1.0, True)
            used.add(lk)
    nq, nf = max(len(p["questions"]) - 1, 1), max(len(fields) - 1, 1)
    fpos = {k: i / nf for i, k in enumerate(fields)}
    pairs = sorted(((score(q, f, abs(i / nq - fpos[k])), q["key"], k) for i, q in enumerate(p["questions"])
                    if q["key"] not in out for k, f in fields.items() if k not in used), reverse=True)
    for s, qk, lk in pairs:
        if s < THRESHOLD:
            break
        if qk in out or lk in used:
            continue
        out[qk] = (lk, round(min(s, 1.0), 2), False)
        used.add(lk)
    # one file upload left on each side is the same upload, whatever its label ("Add Attachments" is the
    # button text in the workbook): pair them at the threshold, as a suggestion like any other match
    for kind in ("file_upload",):
        qs = [q["key"] for q in p["questions"] if q["key"] not in out and q.get("input_type") == kind]
        fs = [k for k, f in fields.items() if k not in used and live_input(f) == kind]
        if len(qs) == 1 and len(fs) == 1:
            out[qs[0]] = (fs[0], THRESHOLD, False)
            used.add(fs[0])
    return out


def short(items: list[str], n: int = 8) -> str:
    return " | ".join(items[:n]) + (f" (+{len(items) - n} more)" if len(items) > n else "")


def cond_str(paths: list[list[str]]) -> str:
    return " OR ".join(" AND ".join(p) for p in paths)


def drift(p: dict, snap: dict, matches: dict) -> list[dict]:
    fields = snap["fields"]
    items: list[dict] = []
    by_key = {q["key"]: q for q in p["questions"]}

    def add(kind: str, q: dict | None, lk: str | None, detail: str) -> None:
        items.append({"kind": kind, "key": q["key"] if q else None, "live_key": lk,
                      "text": (q or {}).get("text") or fields.get(lk, {}).get("question", ""), "detail": detail})

    for qk, (lk, s, linked) in matches.items():
        q, f = by_key[qk], fields[lk]
        if not linked:
            add("match", q, lk, f"suggested link to the live field {f['question']!r} (score {s})")
        if not same_text(q, f):
            add("text", q, lk, f"live: {f['question']!r}" + (f" (hint: {f['hint'][:80]!r})" if f.get("hint") else ""))
        if q.get("required") is not None and q["required"] != f["required"]:
            add("required", q, lk, f"live: {'required' if f['required'] else 'optional'}")
        if live_input(f) != q.get("input_type"):
            add("type", q, lk, f"live: {f['type']} ({live_input(f)}), here: {q.get('input_type')}")
        if f.get("options") and option_list(q):
            qo, fo = {norm(o): o for o in q.get("options") or []}, {norm(o): o for o in f["options"]}
            gone, new = [qo[k] for k in qo if k not in fo], [fo[k] for k in fo if k not in qo]
            if gone or new:
                add("options", q, lk, "; ".join(x for x in (
                    "added: " + short(new) if new else "", "not live: " + short(gone) if gone else "") if x))
        ml = f.get("maxlength")
        cur = (q.get("constraints") or {}).get("max_chars")
        if ml and ml != cur:
            add("limit", q, lk, f"live maxlength {ml}, here: {cur if cur else 'no limit'}")
        if f.get("shown_when") and not q.get("condition_raw"):
            add("condition", q, lk, f"live form shows it only if {cond_str(f['shown_when'])}")
        elif q.get("condition_raw") and not f.get("shown_when"):
            add("condition", q, lk, f"here {q['condition_raw']!r}; live form shows it always")
    matched_live = {lk for lk, _, _ in matches.values()}
    for lk, f in fields.items():
        if lk not in matched_live:
            when = f" (shown if {cond_str(f['shown_when'])})" if f.get("shown_when") else ""
            add("new", None, lk, f"{f['type']}, {'required' if f['required'] else 'optional'}"
                + (f", options: {short(f['options'])}" if f.get("options") else "")
                + (f", max {f['maxlength']} chars" if f.get("maxlength") else "") + when)
    unexplored = any("budget" in w or "did not advance" in w for w in snap.get("warnings", []))
    for q in p["questions"]:
        if q["key"] not in matches:
            hint = " (conditional: maybe in a branch formwatch didn't open)" if q.get("condition_raw") or unexplored else ""
            add("missing", q, None, "not seen on the live form" + hint)
    return items


def link(p: dict, matches: dict, log: list[str]) -> None:
    by_key = {q["key"]: q for q in p["questions"]}
    live_now = {lk for lk, _, _ in matches.values()}
    for qk, (lk, s, linked) in matches.items():
        q = by_key[qk]
        if linked or q.get("live_key") == lk:
            continue
        old = q.get("live_key")
        if old and old in live_now:
            continue  # its old field is matched elsewhere: leave it to the editor
        q["live_key"], q["live_key_suggested"] = lk, True
        log.append(f"~ {p['slug']} {qk}: live_key {old + ' → ' if old else ''}{lk} (suggested, score {s})")


def apply_limits(p: dict, fields: dict, matches: dict, date: str, log: list[str]) -> None:
    by_key = {q["key"]: q for q in p["questions"]}
    for qk, (lk, _, _) in matches.items():
        q, ml = by_key[qk], fields[lk].get("maxlength")
        cons = q.get("constraints") or {}
        if not ml or cons.get("max_chars") == ml:
            continue
        decided = any(v for k, v in cons.items() if k != "note") and not q.get("constraints_suggested")
        if decided:
            continue  # reported as drift; the editor's decision stays
        note = LIVE_NOTE_RE.sub("", cons.get("note", "")).strip()
        live = f"live form {date}: maxlength {ml}"
        q["constraints"] = {**cons, "max_chars": ml, "note": f"{note}; {live}" if note else live}
        q["constraints_suggested"] = True
        log.append(f"~ {p['slug']} {qk}: max_chars {cons.get('max_chars')} → {ml} (suggested)")


def suffix_key(base_key: str, taken: set[str]) -> str:
    m = re.match(r"^([A-Za-z]+\d+)[a-z]?$", base_key)
    base = m.group(1) if m else base_key
    for c in "abcdefghijklmnopqrstuvwxyz":
        if base + c not in taken:
            return base + c
    raise ValueError(f"no free suffix key after {base_key}")


def review_csv(path: Path, p: dict, snap: dict, matches: dict, date: str) -> None:
    fields = snap["fields"]
    pc = copy.deepcopy(p)
    by_key = {q["key"]: q for q in pc["questions"]}
    for qk, (lk, _, _) in matches.items():
        # only what the drift report flags changes, so an unchanged question yields no change
        q, f = by_key[qk], fields[lk]
        if f["question"] and not same_text(q, f):
            q["text"] = f["question"]
        if q.get("required") is not None and q["required"] != f["required"]:
            q["required"] = f["required"]
        if f.get("options") and option_list(q) and \
                {norm(o) for o in f["options"]} != {norm(o) for o in q.get("options") or []}:
            q["options"] = list(f["options"])
        if live_input(f) != q.get("input_type"):
            q["type_raw"], q["input_type"] = LIVE_TYPE.get(f["type"], "free form"), live_input(f)
    for q in pc["questions"]:
        if q["key"] not in matches:
            q["note"] = f"CHECK: not seen on the live form (formwatch {date})" + (f"; {q['note']}" if q.get("note") else "")
    # new live fields go after the question matched to the live field before them
    q_of_live = {lk: qk for qk, (lk, _, _) in matches.items()}
    taken = {q["key"] for q in pc["questions"]}
    prefix = gt.platform_key_prefix(pc)
    prev_q: str | None = None
    inserts: dict[str | None, list[dict]] = {}
    for lk, f in fields.items():
        if lk in q_of_live:
            prev_q = q_of_live[lk]
            continue
        key = suffix_key(prev_q or f"{prefix}0", taken)
        taken.add(key)
        inserts.setdefault(prev_q, []).append({
            "key": key, "text": f["question"], "type_raw": LIVE_TYPE.get(f["type"], "free form"),
            "input_type": live_input(f), "required": f["required"], "options": list(f.get("options") or []),
            "details": f"max {f['maxlength']} chars" if f.get("maxlength") else "",
            "condition_raw": ("if " + cond_str(f["shown_when"])) if f.get("shown_when") else "",
            "resolution": "unmapped", "src": [], "operation": None, "note": f"new on the live form (formwatch {date})"})
    out = inserts.get(None, [])
    for q in pc["questions"]:
        out.append(q)
        out.extend(inserts.get(q["key"], []))
    pc["questions"] = out
    path.parent.mkdir(parents=True, exist_ok=True)
    form_questions_csv(path, pc)


def report_md(slug: str, entry: dict) -> str:
    lines = [f"# {entry['name']} – live form check", "",
             f"formwatch snapshot `{entry['snapshot']}`, captured {entry['captured_at']}, status **{entry['status']}**"
             + (f" ({entry['detail']})" if entry.get("detail") else "") + ".", ""]
    if entry.get("url_differs"):
        lines += [f"**URL differs:** formwatch watches <{entry['url']}>, ground_truth.json has <{entry['url_expected']}>.", ""]
    for w in entry.get("warnings", []):
        lines.append(f"- formwatch warning: {w}")
    if entry.get("warnings"):
        lines.append("")
    titles = {"new": "On the live form, no question here", "missing": "Here, not seen on the live form",
              "text": "Wording differs", "required": "Required differs", "type": "Type differs",
              "options": "Options differ", "limit": "Character limit differs", "condition": "Conditions (for information)",
              "match": "Suggested links (store with --link, accept in the editor)"}
    for kind, title in titles.items():
        its = [i for i in entry["items"] if i["kind"] == kind]
        if not its:
            continue
        lines += [f"## {title} ({len(its)})", ""]
        for i in its:
            lines.append(f"- {('**' + i['key'] + '** ') if i['key'] else ''}{i['text'][:120]}: {i['detail']}")
        lines.append("")
    if not entry["items"] and entry["status"] == "ok":
        lines.append("No differences.")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--snapshots", type=Path, default=DEFAULT_SNAPSHOTS)
    ap.add_argument("-p", "--platforms", help="comma-separated mapper slugs (default: all with a snapshot)")
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="drift reports (default: mappings/live)")
    ap.add_argument("--link", action="store_true", help="store matches as suggested live_key links")
    ap.add_argument("--apply-limits", action="store_true", help="live maxlength → suggested max_chars")
    ap.add_argument("--write-csv", type=Path, metavar="DIR", help="write <slug>-questions.csv for review")
    ap.add_argument("--dry-run", action="store_true", help="never write ground_truth.json")
    args = ap.parse_args()
    if not args.snapshots.is_dir():
        print(f"no snapshots at {args.snapshots}: run formwatch first or pass --snapshots")
        return 1
    data = gt.load(args.file)
    platforms = {p["slug"]: p for p in data["platforms"]}
    want = set(args.platforms.split(",")) if args.platforms else None
    live_json = args.out / "live.json"
    old = json.loads(live_json.read_text(encoding="utf-8")) if live_json.exists() else {}
    # -p only replaces the platforms it checks; the others keep their last result
    result = {"generated": dt.datetime.now().isoformat(timespec="seconds"), "snapshots": str(args.snapshots),
              "platforms": {k: v for k, v in old.get("platforms", {}).items() if want and k not in want}}
    if "legal" in old:  # written by fetch_legal.py --formwatch
        result["legal"] = old["legal"]
    log: list[str] = []
    changed = False
    for path in sorted(args.snapshots.glob("*.json")):
        snap = json.loads(path.read_text(encoding="utf-8"))
        slug = snap.get("mapper_slug") or snap["platform"]
        if want and slug not in want:
            continue
        p = platforms.get(slug)
        if p is None:
            log.append(f"! {path.name}: no platform {slug!r} in {args.file.name} (set mapper_slug in platforms.yaml)")
            continue
        expected = p.get("info_url") if snap.get("kind") == "page" else p.get("form_url")
        url_differs = bool(expected) and not same_url(expected, snap["url"])
        if url_differs:
            log.append(f"! {slug}: formwatch watches {snap['url']}, ground_truth has {expected}")
        if snap.get("kind") == "page":
            log.append(f"  {slug}: info page {path.stem}, status {snap['status']}"
                       + (" (URL differs)" if url_differs else ""))
            continue
        date = (snap.get("captured_at") or "")[:10]
        entry = {"name": p["name"], "snapshot": path.name, "captured_at": snap.get("captured_at"),
                 "status": snap["status"], "detail": snap.get("detail", ""), "url": snap["url"],
                 "url_expected": expected, "url_differs": url_differs, "warnings": snap.get("warnings", []),
                 "items": [], "matches": {}}
        if snap["status"] == "ok":
            matches = match(p, snap["fields"])
            entry["items"] = drift(p, snap, matches)
            entry["matches"] = {k: {"live_key": lk, "score": s, "linked": ln} for k, (lk, s, ln) in matches.items()}
            if args.link:
                before = len(log)
                link(p, matches, log)
                changed |= len(log) > before
            if args.apply_limits:
                before = len(log)
                apply_limits(p, snap["fields"], matches, date, log)
                changed |= len(log) > before
            if args.write_csv:
                csv_path = args.write_csv / f"{slug}-questions.csv"
                review_csv(csv_path, p, snap, matches, date)
                log.append(f"  {slug}: review CSV {csv_path} → update_platform_csv.py {csv_path} --platform {slug} "
                           f"--source \"formwatch {date}\"")
        counts = {}
        for i in entry["items"]:
            counts[i["kind"]] = counts.get(i["kind"], 0) + 1
        log.append(f"  {slug}: {snap['status']}, {len(snap.get('fields', {}))} live fields, "
                   f"{len(entry['matches'])} matched" + (f", {counts}" if counts else ""))
        result["platforms"][slug] = entry
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"{slug}.md").write_text(report_md(slug, entry), encoding="utf-8")
    args.out.mkdir(parents=True, exist_ok=True)
    live_json.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print("\n".join(log) or "no snapshots matched")
    print(f"reports: {args.out}")
    if changed:
        errors = gt.validate(data)
        if errors:
            print("\n".join(errors))
            return 1
        if args.dry_run:
            print("dry run: ground_truth.json not written")
        else:
            gt.dump(data, args.file)
            print(f"wrote {args.file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
