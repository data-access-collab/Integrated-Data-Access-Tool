"""Legal documents for the mapping editor (used by serve.py; standard library only).

Reads the version archive that tools/fetch_legal.py keeps in mappings/legal/history/, compares two versions,
turns an archived page (MHTML from formwatch's browser, raw HTML from urllib) into one HTML file the editor can show
in a sandboxed frame, and starts fetch_legal.py with a progress file.
"""

from __future__ import annotations

import base64
import difflib
import email
import email.policy
import gzip
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import passages as passages_mod  # tools/ (serve.py puts it on the path)
from live_api import ID_RE, FormwatchError

MAPPINGS = Path(__file__).resolve().parent.parent
LEGAL = MAPPINGS / "legal"
HISTORY = LEGAL / "history"
TOOLS = MAPPINGS / "tools"
PROGRESS = LEGAL / ".fetch-progress.json"
LOCK = LEGAL / ".fetch.lock"
LOG = LEGAL / ".fetch.log"


def history() -> dict:
    try:
        return json.loads((HISTORY / "index.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def version(doc_id: str, ref: str | None) -> tuple[dict, list[dict]]:
    """A document's version by its hash prefix (default: the newest), and all its versions."""
    if not ID_RE.match(doc_id):
        raise FormwatchError(400, "bad document id")
    versions = history().get(doc_id, [])
    if not versions:
        raise FormwatchError(404, f"no archived versions of {doc_id}: run fetch_legal.py (--seed-history once)")
    if not ref:
        return versions[-1], versions
    for v in versions:
        if v["sha256"].startswith(ref):
            return v, versions
    raise FormwatchError(404, "no such version")


def text_of(v: dict) -> str:
    return (HISTORY / v["files"]["txt"]).read_text(encoding="utf-8")


def document(doc_id: str, ref: str | None) -> dict:
    v, versions = version(doc_id, ref)
    return {"id": doc_id, "version": v, "versions": versions, "text": text_of(v)}


def anchors(doc_id: str, ref: str | None, passages: list[dict]) -> dict:
    """Where each passage is in a version: ok (verbatim), changed (closest wording) or missing."""
    v, _ = version(doc_id, ref)
    text = text_of(v)
    return {"version": v["sha256"], "anchors": {p.get("id"): passages_mod.anchor(text, p) for p in passages[:500]
                                                 if isinstance(p, dict)}}


def passage_status(data: dict) -> dict:
    """{doc id: {passage id: "ok"|"changed"|"missing"}} in each document's newest version (for Issues)."""
    out = {}
    for d in data.get("legal_documents", []):
        if not d.get("passages") or not history().get(d["id"]):
            continue
        text = text_of(history()[d["id"]][-1])
        out[d["id"]] = {p["id"]: passages_mod.anchor(text, p)["status"] for p in d["passages"]}
    return out


def _words(line: str) -> list[str]:
    return re.findall(r"\s+|[^\s]+", line)


def diff(doc_id: str, a: str, b: str) -> dict:
    """Line by line (the copies keep one paragraph per line); changed lines that still resemble each other are
    compared word by word. rows: {"t": "=", "a"} | {"t": "-", "a"} | {"t": "+", "b"} | {"t": "~", "w": [[op, text]…]}
    with op "=", "-" or "+"."""
    va, _ = version(doc_id, a)
    vb, _ = version(doc_id, b)
    la, lb = text_of(va).splitlines(), text_of(vb).splitlines()
    rows: list[dict] = []
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            rows += [{"t": "=", "a": x} for x in la[i1:i2]]
            continue
        old, new = la[i1:i2], lb[j1:j2]
        if op == "replace":
            # pair up lines that still say much the same, word by word; the rest are plain removals/additions
            for k in range(max(len(old), len(new))):
                x = old[k] if k < len(old) else None
                y = new[k] if k < len(new) else None
                if x is not None and y is not None and difflib.SequenceMatcher(None, x, y).ratio() >= 0.5:
                    wa, wb = _words(x), _words(y)
                    w = []
                    for wop, a1, a2, b1, b2 in difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_opcodes():
                        if wop == "equal":
                            w.append(["=", "".join(wa[a1:a2])])
                        else:
                            if a2 > a1:
                                w.append(["-", "".join(wa[a1:a2])])
                            if b2 > b1:
                                w.append(["+", "".join(wb[b1:b2])])
                    rows.append({"t": "~", "w": w})
                else:
                    if x is not None:
                        rows.append({"t": "-", "a": x})
                    if y is not None:
                        rows.append({"t": "+", "b": y})
        else:
            rows += [{"t": "-", "a": x} for x in old] + [{"t": "+", "b": y} for y in new]
    changed = sum(r["t"] != "=" for r in rows)
    return {"id": doc_id, "a": va, "b": vb, "changed": changed, "rows": rows}


def mhtml_to_html(raw: bytes) -> str:
    """One self-contained HTML file from an MHTML archive: images, styles and fonts become data: URLs."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    root, parts = None, {}
    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        body = part.get_payload(decode=True) or b""
        loc = part.get("Content-Location", "")
        cid = (part.get("Content-ID") or "").strip("<>")
        if root is None and ctype == "text/html":
            root = body.decode(part.get_content_charset() or "utf-8", errors="replace")
            continue
        uri = f"data:{ctype};base64,{base64.b64encode(body).decode()}"
        if ctype == "text/css":  # small enough to inline as text, and keeps its own url(…) references working
            uri = f"data:text/css;charset=utf-8;base64,{base64.b64encode(body).decode()}"
        if loc:
            parts[loc] = uri
        if cid:
            parts[f"cid:{cid}"] = uri
    if root is None:
        raise FormwatchError(415, "the archive holds no HTML page")
    for ref in sorted(parts, key=len, reverse=True):  # longest first: a URL can be the prefix of another
        root = root.replace(ref, parts[ref]).replace(ref.replace("&", "&amp;"), parts[ref])
    return root


SCRIPT = re.compile(r"<script\b[^>]*>.*?</script\s*>", re.I | re.S)


def page(doc_id: str, ref: str | None, url: str = "") -> tuple[bytes, str]:
    """The archived page of a version, as (bytes, content type): HTML (from MHTML or raw HTML) or the PDF.
    Scripts are removed (the frame's sandbox blocks them anyway). A raw HTML copy gets <base href> to its URL,
    so its relative links and styles resolve against the platform's site, not the editor."""
    v, _ = version(doc_id, ref)
    files = v.get("files", {})
    if "mhtml" in files:
        html = mhtml_to_html(gzip.decompress((HISTORY / files["mhtml"]).read_bytes()))
        return SCRIPT.sub("", html).encode("utf-8"), "text/html; charset=utf-8"
    if "html" in files:
        html = SCRIPT.sub("", gzip.decompress((HISTORY / files["html"]).read_bytes()).decode("utf-8", errors="replace"))
        if url and not re.search(r"<base\b", html, re.I):
            base = f'<base href="{url.replace(chr(34), "%22")}">'
            html = re.sub(r"(<head\b[^>]*>)", lambda m: m.group(1) + base, html, count=1, flags=re.I) if re.search(r"<head\b", html, re.I) else base + html
        return html.encode("utf-8"), "text/html; charset=utf-8"
    if "pdf" in files:
        return (HISTORY / files["pdf"]).read_bytes(), "application/pdf"
    raise FormwatchError(404, "only the text was kept of this version")


# --------------------------------------------------------------------------- fetching

def running() -> int | None:
    try:
        pid = json.loads(LOCK.read_text(encoding="utf-8"))["pid"]
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, json.JSONDecodeError, KeyError):
        return None
    return pid if b"fetch_legal.py" in cmd else None


def progress() -> dict:
    try:
        prog = json.loads(PROGRESS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        prog = None
    pid = running()
    if prog and prog.get("state") == "running" and not pid:
        prog["state"] = "interrupted"
    log = LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-40:] if LOG.exists() else []
    return {"progress": prog, "running": [pid] if pid else [], "log": log}


def start(data_file: Path, ids: list[str], mode: str, known: set[str]) -> int:
    if running():
        raise FormwatchError(409, "fetch_legal.py is already running")
    bad = [i for i in ids if not isinstance(i, str) or not ID_RE.match(i) or i not in known]
    if bad:
        raise FormwatchError(400, f"unknown document ids: {bad}")
    if mode not in ("urllib", "formwatch"):
        raise FormwatchError(400, "mode must be urllib or formwatch")
    args = [sys.executable, str(TOOLS / "fetch_legal.py"), "--file", str(data_file), "--progress", str(PROGRESS),
            *(["--formwatch"] if mode == "formwatch" else []), *ids]
    LEGAL.mkdir(exist_ok=True)
    with LOG.open("w", encoding="utf-8") as log:
        log.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {' '.join(args[1:])}\n")
        log.flush()
        proc = subprocess.Popen(args, cwd=MAPPINGS, stdout=log, stderr=subprocess.STDOUT,  # noqa: S603
                                stdin=subprocess.DEVNULL, start_new_session=True,
                                env={**os.environ, "PYTHONUNBUFFERED": "1"})  # the log fills line by line
    LOCK.write_text(json.dumps({"pid": proc.pid, "started": time.strftime("%Y-%m-%dT%H:%M:%S")}), encoding="utf-8")
    return proc.pid

