#!/usr/bin/env python3
"""Local mapping editor for mappings/ground_truth.json.

    python3 mappings/editor/serve.py            # opens http://127.0.0.1:8765
    python3 mappings/editor/serve.py --port 9000 --no-browser --file other.json
    python3 mappings/editor/serve.py --formwatch ~/formwatch   # where formwatch lives (default: ../formwatch)

Standard library only. Binds to 127.0.0.1. Every save is validated, refused if
the file changed on disk since it was loaded, and the previous version is kept in
mappings/.backups/.
"""

from __future__ import annotations

import argparse
import json
import urllib.parse
import subprocess
import sys
import time
import webbrowser
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
sys.path.insert(0, str(TOOLS))
import gt  # noqa: E402
import legal_api  # noqa: E402
from live_api import Formwatch, FormwatchError  # noqa: E402

BACKUPS = HERE.parent / ".backups"
LIVE = HERE.parent / "live" / "live.json"  # written by tools/formwatch_sync.py
KEEP_BACKUPS = 100


class Handler(SimpleHTTPRequestHandler):
    data_file: Path = gt.GROUND_TRUTH
    formwatch: Formwatch = Formwatch(gt.ROOT.parent / "formwatch")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def log_message(self, fmt, *args):  # quieter: only API calls
        if "/api/" in (self.path or ""):
            super().log_message(fmt, *args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, status: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def mtime(self) -> str:
        # A string: nanosecond integers exceed JavaScript's safe integer range.
        return str(self.data_file.stat().st_mtime_ns)

    def live_get(self, path: str, query: dict):
        fw = self.formwatch
        if path == "/api/live":
            return {**fw.overview(), "sync": json.loads(LIVE.read_text()) if LIVE.exists() else None}
        if path == "/api/live/progress":
            return fw.progress()
        if path == "/api/live/diff":
            return fw.diff(*(query.get(k, [""])[0] for k in ("platform", "a", "b")))
        return None

    def legal_get(self, path: str, query: dict):
        q = {k: v[0] for k, v in query.items()}
        if path == "/api/legal/progress":
            return legal_api.progress()
        if path == "/api/legal/doc":
            return legal_api.document(q.get("id", ""), q.get("version"))
        if path == "/api/legal/diff":
            return legal_api.diff(q.get("id", ""), q.get("a", ""), q.get("b", ""))
        return None

    def send_page(self, body: bytes, ctype: str, attachment: str = "") -> None:
        """An archived page or file: never run as a page of the editor (archived pages carry the platform's own
        scripts). CSP sandbox blocks scripts; allow-same-origin lets the editor mark passages in a framed copy."""
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", "sandbox allow-same-origin")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/api/legal/page":
            q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            try:
                doc = next((d for d in gt.load(self.data_file).get("legal_documents", []) if d.get("id") == q.get("id")), {})
                body, ctype = legal_api.page(q.get("id", ""), q.get("version"), doc.get("url", ""))
            except FormwatchError as e:
                return self.send_json(e.status, {"error": str(e)})
            return self.send_page(body, ctype)
        if url.path.startswith("/api/legal/"):
            try:
                result = self.legal_get(url.path, urllib.parse.parse_qs(url.query))
            except FormwatchError as e:
                return self.send_json(e.status, {"error": str(e)})
            if result is None:
                return self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return self.send_json(HTTPStatus.OK, result)
        if url.path == "/api/live/file":
            try:
                body, ctype, name = self.formwatch.history_file(urllib.parse.parse_qs(url.query).get("path", [""])[0])
            except FormwatchError as e:
                return self.send_json(e.status, {"error": str(e)})
            return self.send_page(body, ctype, name if ctype in ("multipart/related", "application/octet-stream") else "")
        if url.path.startswith("/api/live"):
            try:
                result = self.live_get(url.path, urllib.parse.parse_qs(url.query))
            except FormwatchError as e:
                return self.send_json(e.status, {"error": str(e)})
            if result is None:
                return self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return self.send_json(HTTPStatus.OK, result)
        if self.path.startswith("/api/icon/"):
            # one of idat's icons (allowlist.json → icons.json), for the group and help-card previews
            body = gt.icon_svg(urllib.parse.unquote(self.path.removeprefix("/api/icon/")))
            if body is None:
                return self.send_json(HTTPStatus.NOT_FOUND, {"error": "no such icon"})
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return None
        if self.path == "/api/data":
            data = gt.load(self.data_file)
            passage_status = legal_api.passage_status(data)
            orda = json.loads(gt.ORDA_TERMS.read_text()) if gt.ORDA_TERMS.exists() else {"terms": []}
            return self.send_json(HTTPStatus.OK, {
                "data": data,
                "mtime": self.mtime(),
                "file": self.data_file.name,
                "orda": orda,
                "live": json.loads(LIVE.read_text()) if LIVE.exists() else None,
                # versions of the legal documents (tools/fetch_legal.py): which changed since they were reviewed
                "passage_status": passage_status,  # where the passages are in each document's newest version
                "legal_history": {i: [{k: v.get(k) for k in ("sha256", "retrieved", "source", "chars")} for v in vs]
                                  for i, vs in legal_api.history().items()},
                "implemented_operations": gt.implemented_operations(),
                "enums": {
                    "categories": gt.category_keys(data), "category_labels": gt.CATEGORY_LABELS, "input_types": gt.INPUT_TYPES,
                    "icons": sorted(gt.idat_icons()),
                    "card_tones": gt.CARD_TONES, "constraint_formats": gt.CONSTRAINT_FORMATS,
                    "resolutions": gt.RESOLUTIONS, "granularities": gt.GRANULARITIES,
                    "orda_matches": gt.ORDA_MATCHES,
                    "relations": gt.RELATIONS, "routes": gt.ROUTES,
                    "platform_types": gt.PLATFORM_TYPES, "modalities": gt.MODALITIES,
                    "consent_kinds": gt.CONSENT_KINDS, "document_kinds": gt.DOCUMENT_KINDS,
                    "document_statuses": gt.DOCUMENT_STATUSES,
                    "prefill_scopes": gt.PREFILL_SCOPES, "default_profile_fields": gt.DEFAULT_PROFILE_FIELDS,
                },
            })
        if self.path in ("/", ""):
            self.path = "/index.html"
        return super().do_GET()

    def do_PUT(self):
        if self.path != "/api/data":
            return self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        try:
            body = self.read_json()
        except json.JSONDecodeError:
            return self.send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid JSON"})
        if body.get("mtime") != self.mtime():
            return self.send_json(HTTPStatus.CONFLICT, {
                "error": "The file changed on disk since it was loaded (another tab, an import "
                         "or git). Reload to get the current version; your edits are not saved."
            })
        data = body.get("data") or {}
        errors = gt.validate(data)
        if errors:
            return self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "invalid", "errors": errors})
        BACKUPS.mkdir(exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        (BACKUPS / f"{self.data_file.stem}-{stamp}.json").write_bytes(self.data_file.read_bytes())
        for old in sorted(BACKUPS.glob(f"{self.data_file.stem}-*.json"))[:-KEEP_BACKUPS]:
            old.unlink()
        gt.dump(data, self.data_file)
        return self.send_json(HTTPStatus.OK, {"mtime": self.mtime()})

    def post_export(self, _body):
        proc = subprocess.run(  # noqa: S603 (fixed local script)
            [sys.executable, str(TOOLS / "export_idat.py"), "--file", str(self.data_file)],
            capture_output=True, text=True, timeout=120, check=False,
        )
        return {"ok": proc.returncode == 0, "output": proc.stdout + proc.stderr}

    def post_live_run(self, body):
        pid = self.formwatch.start(body.get("platforms") or [], bool(body.get("sessions_only")))
        return {"ok": True, "pid": pid}

    def post_live_stop(self, _body):
        return {"ok": True, "stopped": self.formwatch.stop()}

    def post_live_sync(self, _body):
        result = self.formwatch.sync(self.data_file)
        result["live"] = json.loads(LIVE.read_text()) if LIVE.exists() else None
        return result

    def post_legal_fetch(self, body):
        known = {d["id"] for d in gt.load(self.data_file).get("legal_documents", [])}
        pid = legal_api.start(self.data_file, body.get("ids") or [], body.get("mode", "urllib"), known)
        return {"ok": True, "pid": pid}

    def post_legal_anchor(self, body):
        return legal_api.anchors(body.get("id", ""), body.get("version"), body.get("passages") or [])

    POST_ROUTES = {"/api/export": post_export, "/api/legal/anchor": post_legal_anchor, "/api/live/run": post_live_run,
                   "/api/live/stop": post_live_stop, "/api/live/sync": post_live_sync,
                   "/api/legal/fetch": post_legal_fetch}

    def do_POST(self):
        handler = self.POST_ROUTES.get(self.path)
        if handler is None:
            return self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        try:
            body = self.read_json()
        except json.JSONDecodeError:
            return self.send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid JSON"})
        if not isinstance(body, dict):
            return self.send_json(HTTPStatus.BAD_REQUEST, {"error": "expected a JSON object"})
        try:
            return self.send_json(HTTPStatus.OK, handler(self, body))
        except FormwatchError as e:
            return self.send_json(e.status, {"error": str(e)})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--formwatch", type=Path, default=gt.ROOT.parent / "formwatch",
                    help="formwatch checkout for the Live forms page (default: next to idat)")
    args = ap.parse_args()
    if not args.file.exists():
        print(f"{args.file} not found. Run mappings/tools/import_workbook.py first.", file=sys.stderr)
        return 1
    Handler.data_file = args.file.resolve()
    Handler.formwatch = Formwatch(args.formwatch.expanduser())
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Mapping editor on {url} editing {Handler.data_file} (Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
