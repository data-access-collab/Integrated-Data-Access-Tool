#!/usr/bin/env python3
"""Save a text copy of every legal document in ground_truth.json ("legal_documents").

    python3 mappings/tools/fetch_legal.py            # fetch all documents with a URL
    python3 mappings/tools/fetch_legal.py tiktok-research-terms google-privacy
    python3 mappings/tools/fetch_legal.py --formwatch    # take formwatch's captures (../formwatch/data/documents)

Each copy goes to mappings/legal/<id>.txt: a header (title, URL, date, SHA-256 of the text)
and the page's visible text. The document's "snapshot" in ground_truth.json records the date,
the hash and the number of characters, so a later run reports which documents changed.

Pages that refuse automated requests (Meta) or are rendered by JavaScript (little or no
text) are reported and keep their previous copy. Save those from a browser instead
(e.g. "Save as text" or print to PDF) under the same name.

--formwatch takes the copies formwatch made in its signed-in browser of every document the forms link to
(formwatch.py run archives them in data/documents/). A capture belongs to a document when its URL, the URL it
redirected to, or one of the document's "urls" aliases is the same apart from the fragment, tracking and
language parameters and a trailing slash. Its text and PDF are copied to legal/<id>.txt/.pdf (a PDF saved by
hand is kept). Links that match no document, and documents a form linked to before but no longer does, are
written to mappings/live/legal.md and to live.json, where the editor lists them under Issues.

Versions: every copy whose text is new (by SHA-256) is also kept in mappings/legal/history/<id>/<date>-<sha8>.txt,
with the page it came from beside it (.html.gz from a urllib fetch, .mhtml.gz from formwatch's browser, .pdf),
and listed in legal/history/index.json. The editor's Legal page shows the versions and their differences.

    python3 mappings/tools/fetch_legal.py --seed-history     # once: keep today's copies as the first versions
    python3 mappings/tools/fetch_legal.py --progress FILE    # write progress for the editor (as formwatch does)
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

import gt

LEGAL_DIR = gt.ROOT / "mappings" / "legal"
# A generic browser-like client name: some sites reject unknown user agents.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
MIN_CHARS = 1500  # less than this is a JavaScript shell or an error page, not the document
FORMWATCH_DOCS = gt.ROOT.parent / "formwatch" / "data" / "documents"
LIVE_DIR = gt.ROOT / "mappings" / "live"
HISTORY = LEGAL_DIR / "history"
IGNORED_PARAMS = re.compile(r"^(utm_.*|gclid|fbclid|_ga|_gl|ref_src|hl|lang|locale)$", re.I)


def url_key(url: str) -> tuple:
    s = urlsplit(url.strip())
    query = urlencode(sorted((k, v) for k, v in parse_qsl(s.query) if not IGNORED_PARAMS.match(k)))
    return s.netloc.lower().removeprefix("www."), s.path.rstrip("/"), query


class TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "head"}
    BLOCK = {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "td", "dt", "dd"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.title = ""
        self._in_title = False
        self.hidden: list = []  # [tag, depth] while inside an element with the hidden attribute (config data)

    def handle_starttag(self, tag, attrs):
        if self.hidden:
            self.hidden[1] += tag == self.hidden[0]
            return
        if any(k == "hidden" for k, _ in attrs):
            self.hidden = [tag, 1]
            return
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[0]:
                self.hidden[1] -= 1
                if not self.hidden[1]:
                    self.hidden = []
            return
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.hidden:
            return
        if self._in_title:
            self.title += data
        if not self.skip:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in raw.splitlines()]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def fetch(url: str) -> tuple[str, str, bytes]:
    """(page title, visible text, the raw HTML as received)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        raw = resp.read()
        if raw.startswith(b"%PDF") or resp.headers.get_content_type() == "application/pdf":
            # no PDF parser in the standard library: the copy saved by hand (text + .pdf) is kept
            raise ValueError("the URL serves a PDF: save its text by hand (legal/<id>.txt, .pdf)")
    html = raw.decode(charset, errors="replace")
    parser = TextExtractor()
    parser.feed(html)
    return parser.title.strip(), parser.text(), raw


# --------------------------------------------------------------------------- versions and progress

def load_history() -> dict:
    path = HISTORY / "index.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def archive(doc_id: str, text: str, digest: str, day: str, source: str, files: dict[str, bytes | None]) -> dict | None:
    """Keep a version in legal/history/<id>/ when its text hash differs from the newest one there.
    files: {".html.gz": raw bytes (compressed here), ".mhtml.gz": …, ".pdf": …}. When the text is unchanged, the
    newest version only gains the page copies it lacks. Returns the new or completed entry, else None."""
    index = load_history()
    versions = index.setdefault(doc_id, [])
    same = versions and versions[-1]["sha256"] == digest
    entry = versions[-1] if same else {"sha256": digest, "retrieved": day, "source": source, "chars": len(text),
                                       "files": {}}
    stored = entry["files"]
    stem = stored["txt"].removesuffix(".txt") if same else f"{doc_id}/{day}-{digest[:8]}"
    added = False
    (HISTORY / doc_id).mkdir(parents=True, exist_ok=True)
    if not same:
        stored["txt"] = f"{stem}.txt"
        (HISTORY / f"{stem}.txt").write_text(text + "\n", encoding="utf-8")
    for ext, blob in files.items():
        kind = ext.lstrip(".").removesuffix(".gz")
        if not blob or kind in stored:  # an unchanged text gains the page copies its version lacks, no more
            continue
        (HISTORY / f"{stem}{ext}").write_bytes(gzip.compress(blob, mtime=0) if ext.endswith(".gz") else blob)
        stored[kind] = f"{stem}{ext}"
        added = True
    if same and not added:
        return None
    if not same:
        versions.append(entry)
    tmp = HISTORY / "index.json.tmp"
    tmp.write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(HISTORY / "index.json")
    return entry


def body_of(copy: Path) -> str:
    """The document text of a legal/<id>.txt copy, without the header this tool writes above it."""
    text = copy.read_text(encoding="utf-8")
    head, sep, rest = text.partition("\n\n")
    return (rest if sep and re.search(r"^(Title|URL|Retrieved|SHA-256)", head, re.M) else text).strip()


def formwatch_page(ddir: Path, capture_id: str, digest: str) -> bytes | None:
    """The MHTML formwatch kept of this capture (its data/history), if any."""
    hist = ddir.parent / "history"
    try:
        index = json.loads((hist / "index.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    for v in reversed(index.get("documents", {}).get(capture_id, [])):
        if v.get("sha") == digest and v.get("files", {}).get("mhtml"):
            return gzip.decompress((hist / v["files"]["mhtml"]).read_bytes())
    return None


class Progress:
    """The progress file the editor reads (the format formwatch writes), one row per document."""

    def __init__(self, path: Path | None, docs: list[dict], mode: str):
        self.path = path
        self.state = {"run_id": time.strftime("%Y%m%d-%H%M%S"), "pid": os.getpid(), "state": "running",
                      "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "finished": None, "args": {"mode": mode},
                      "platforms": [{"id": d["id"], "name": d.get("title", d["id"]), "kind": "document",
                                     "state": "queued"} for d in docs]}
        self.write()

    def update(self, doc_id: str, **kw) -> None:
        for e in self.state["platforms"]:
            if e["id"] == doc_id:
                e.update(kw)
        self.write()

    def finish(self, state: str = "done") -> None:
        self.state.update(state=state, finished=time.strftime("%Y-%m-%dT%H:%M:%S"))
        for e in self.state["platforms"]:
            if e["state"] in ("queued", "running"):
                e["state"] = "skipped"
        self.write()

    def write(self) -> None:
        if self.path:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)


def seed_history(data: dict) -> int:
    """Keep today's copies (legal/<id>.txt, .pdf) as the first versions of every document that has one."""
    n = 0
    for doc in data.get("legal_documents", []):
        snap = doc.get("snapshot") or {}
        copy = gt.ROOT / "mappings" / snap["file"] if snap.get("file") else None
        if not copy or not copy.exists():
            continue
        text = body_of(copy)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        pdf = gt.ROOT / "mappings" / snap["pdf"] if snap.get("pdf") else None
        entry = archive(doc["id"], text, digest, snap.get("retrieved") or time.strftime("%Y-%m-%d"),
                        snap.get("source", "browser" if pdf else "urllib"),
                        {".pdf": pdf.read_bytes() if pdf and pdf.exists() else None})
        n += entry is not None
    print(f"kept {n} documents as their first version in {HISTORY}")
    return n


def from_formwatch(data: dict, ddir: Path, ids: list[str]) -> int:
    """Copy formwatch's captures into legal/ and report the links that match no document."""
    captures = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(ddir.glob("*.json")) if p.name != "index.json"]
    by_key: dict[tuple, dict] = {}
    for doc in data.get("legal_documents", []):
        for u in [doc.get("url"), *doc.get("urls", [])]:
            if u:
                by_key.setdefault(url_key(u), doc)
    matched: dict[str, list[dict]] = {}
    unmatched = []
    for c in captures:
        doc = by_key.get(url_key(c["url"])) or by_key.get(url_key(c.get("final_url") or c["url"]))
        if doc is None:
            unmatched.append(c)
        else:
            matched.setdefault(doc["id"], []).append(c)
    changed = saved = 0
    for doc in data.get("legal_documents", []):
        caps = matched.get(doc["id"])
        if not caps or (ids and doc["id"] not in ids):
            continue
        # several links can lead to one document (with and without ?hl=en): the newest good capture wins
        good = sorted((c for c in caps if c.get("sha256")), key=lambda c: c.get("captured_at", ""))
        if not good:
            print(f"!  {doc['id']}: formwatch could not capture it ({caps[-1].get('last_status', caps[-1]['status'])})")
            continue
        c = good[-1]
        src = ddir / f"{c['id']}.txt"
        text = src.read_text(encoding="utf-8").strip() if src.exists() else ""
        if not text:
            print(f"!  {doc['id']}: formwatch's capture {c['id']} has no text")
            continue
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        prev = doc.get("snapshot") or {}
        if prev.get("sha256") == digest:
            note = "unchanged"
        elif prev.get("source") == "formwatch":
            note = "CHANGED"
        else:
            note = "new copy from formwatch" if prev else "new"  # a different extractor: not comparable
        changed += note == "CHANGED"
        day = c["captured_at"][:10]
        header = (f"Title: {doc['title']}\nSource: formwatch data/documents/{c['id']}.txt\nURL: {c['url']}\n"
                  f"Retrieved: {day}\nSHA-256 (text below): {digest}\n\n")
        (LEGAL_DIR / f"{doc['id']}.txt").write_text(header + text + "\n", encoding="utf-8")
        snap = {"file": f"legal/{doc['id']}.txt", "retrieved": day, "sha256": digest, "chars": len(text),
                "source": "formwatch", "formwatch_id": c["id"], "linked_from": c.get("linked_from", [])}
        pdf, own_pdf = ddir / f"{c['id']}.pdf", LEGAL_DIR / f"{doc['id']}.pdf"
        if pdf.exists() and (not own_pdf.exists() or prev.get("source") == "formwatch"):
            shutil.copyfile(pdf, own_pdf)  # a PDF saved by hand from a browser stays
        if own_pdf.exists():
            snap["pdf"] = f"legal/{doc['id']}.pdf"
        doc["snapshot"], doc["checked"] = snap, day
        archive(doc["id"], text, digest, day, "formwatch",
                {".mhtml.gz": formwatch_page(ddir, c["id"], c["sha256"]), ".pdf": pdf.read_bytes() if pdf.exists() else None})
        saved += 1
        print(f"{'*' if note == 'CHANGED' else '+'}  {doc['id']}: {len(text)} characters, {note} ({c['id']})")

    linked_now = set(matched)
    no_longer = [d for d in data.get("legal_documents", [])
                 if (d.get("snapshot") or {}).get("source") == "formwatch" and d["id"] not in linked_now]
    write_live_legal(unmatched, no_longer, [c for cs in matched.values() for c in cs], ddir)
    print(f"\nsaved {saved}, changed since the last formwatch copy: {changed}; "
          f"{len(unmatched)} linked documents match no entry, {len(no_longer)} no longer linked "
          f"(see {LIVE_DIR / 'legal.md'})")
    return saved


def write_live_legal(unmatched: list[dict], no_longer: list[dict], matched: list[dict], ddir: Path) -> None:
    """mappings/live/legal.md for reading, and live.json's "legal" section for the editor's Issues."""
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    status = lambda c: c.get("last_status", c["status"])
    legal = {"generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "documents": str(ddir),
             "unmatched": [{"url": c["url"], "title": c.get("title", ""), "status": status(c),
                            "linked_from": c.get("linked_from", []), "formwatch_id": c["id"]} for c in unmatched],
             "no_longer_linked": [{"id": d["id"], "title": d["title"], "url": d.get("url", ""),
                                   "linked_from": d["snapshot"].get("linked_from", [])} for d in no_longer],
             "failed": [{"url": c["url"], "status": status(c), "detail": c.get("detail", "")}
                        for c in matched + unmatched if status(c) != "ok"]}
    live_json = LIVE_DIR / "live.json"
    live = json.loads(live_json.read_text(encoding="utf-8")) if live_json.exists() else {}
    live["legal"] = legal
    live_json.write_text(json.dumps(live, indent=1, ensure_ascii=False), encoding="utf-8")
    md = [f"# Legal documents linked from the forms ({legal['generated'][:10]})", "",
          f"From formwatch's captures in `{ddir}`. Add the documents below to `legal_documents` in "
          "ground_truth.json (or as a `urls` alias of an existing one), then run `fetch_legal.py --formwatch` again.", ""]
    md += ["## Linked from a form, but no document in ground_truth.json", ""]
    md += [f"- {c['url']} ({c['title'] or 'no title'}, {c['status']}): {'; '.join(c['linked_from'])}"
           for c in legal["unmatched"]] or ["None."]
    md += ["", "## Linked before, but no form links to it any more", ""]
    md += [f"- `{d['id']}` {d['title']}: was linked from {'; '.join(d['linked_from']) or '?'}"
           for d in legal["no_longer_linked"]] or ["None."]
    md += ["", "## Not captured on the last run", ""]
    md += [f"- {c['url']}: {c['status']} {c['detail']}".rstrip() for c in legal["failed"]] or ["None."]
    (LIVE_DIR / "legal.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*", help="only these document ids")
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--formwatch", nargs="?", type=Path, const=FORMWATCH_DOCS, metavar="DIR",
                    help=f"take formwatch's captures instead of fetching (default: {FORMWATCH_DOCS})")
    ap.add_argument("--progress", type=Path, metavar="FILE", help="write progress as JSON (for the editor)")
    ap.add_argument("--seed-history", action="store_true", help="keep the current copies as first versions, then stop")
    args = ap.parse_args()

    data = gt.load(args.file)
    if args.seed_history:
        seed_history(data)
        return 0
    if args.formwatch:
        if not args.formwatch.is_dir():
            print(f"no formwatch documents at {args.formwatch}: run formwatch first or pass the directory")
            return 1
        todo = [d for d in data.get("legal_documents", []) if not args.ids or d["id"] in args.ids]
        progress = Progress(args.progress, todo, "formwatch")
        before = {d["id"]: (d.get("snapshot") or {}).get("sha256") for d in todo}
        from_formwatch(data, args.formwatch, args.ids)
        for d in todo:
            sha = (d.get("snapshot") or {}).get("sha256")
            if (d.get("snapshot") or {}).get("source") == "formwatch":
                progress.update(d["id"], state="ok", detail="unchanged" if sha == before[d["id"]] else "new version")
        errors = gt.validate(data)
        if errors:
            print("\n".join(errors))
            progress.finish("failed")
            return 1
        gt.dump(data, args.file)
        progress.finish()
        return 0
    LEGAL_DIR.mkdir(exist_ok=True)
    today = time.strftime("%Y-%m-%d")
    changed = saved = 0
    todo = [d for d in data.get("legal_documents", []) if not args.ids or d["id"] in args.ids]
    progress = Progress(args.progress, todo, "urllib")
    for doc in todo:
        if not doc.get("url"):
            print(f"-  {doc['id']}: no URL")
            progress.update(doc["id"], state="skipped", detail="no URL")
            continue
        progress.update(doc["id"], state="running")
        try:
            title, text, raw = fetch(doc.get("fetch_url") or doc["url"])  # fetch_url: a machine-readable copy (EUR-Lex → Cellar)
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            print(f"!  {doc['id']}: {e}")
            progress.update(doc["id"], state="error", detail=str(e)[:200])
            continue
        if len(text) < MIN_CHARS:
            print(f"!  {doc['id']}: only {len(text)} characters (JavaScript page?); save it from a browser")
            progress.update(doc["id"], state="no_fields", detail=f"only {len(text)} characters: save it from a browser")
            continue
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        prev = doc.get("snapshot") or {}
        note = "unchanged" if prev.get("sha256") == digest else ("CHANGED" if prev else "new")
        changed += note == "CHANGED"
        header = (f"Title: {doc['title']}\nPage title: {title}\nURL: {doc['url']}\n"
                  f"Retrieved: {today}\nSHA-256 (text below): {digest}\n\n")
        (LEGAL_DIR / f"{doc['id']}.txt").write_text(header + text + "\n", encoding="utf-8")
        doc["snapshot"] = {"file": f"legal/{doc['id']}.txt", "retrieved": today, "sha256": digest, "chars": len(text)}
        doc["checked"] = today
        archive(doc["id"], text, digest, today, "urllib", {".html.gz": raw})
        saved += 1
        progress.update(doc["id"], state="ok", detail=note, chars=len(text))
        print(f"{'*' if note == 'CHANGED' else '+'}  {doc['id']}: {len(text)} characters, {note}")
    gt.dump(data, args.file)
    progress.finish()
    print(f"\nsaved {saved}, changed since the last copy: {changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
