"""formwatch runs for the mapping editor's Live forms page (used by serve.py; standard library only).

formwatch lives in its own repo, by default next to idat (../formwatch). The editor reads its data/
directory (snapshots, history, changes.csv, progress.json, run.log) and starts or stops runs with
formwatch's own virtualenv. Nothing here signs in, clicks or submits: formwatch does the capturing.
"""

from __future__ import annotations

import csv
import gzip
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
SNAPSHOT_KEYS = ("platform", "mapper_slug", "name", "kind", "url", "final_url", "captured_at", "status", "detail",
                 "warnings", "branches_explored", "duration_s")


class FormwatchError(Exception):
    """A request the Live forms page cannot carry out (bad id, formwatch missing, a run in progress)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class Formwatch:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.data = self.root / "data"
        self._platforms: tuple[float, list[dict]] | None = None

    # ---------------------------------------------------------------- basics
    @property
    def python(self) -> Path | None:
        py = self.root / ".venv" / "bin" / "python"
        return py if (self.root / "formwatch.py").is_file() and py.exists() else None

    def installed(self) -> bool:
        return self.python is not None

    def running(self) -> list[int]:
        """Pids of formwatch processes that use the browser profile (run or setup), found in /proc:
        this also sees runs started from a terminal, cron or another tool, not only from the editor."""
        pids = []
        for proc in Path("/proc").iterdir():
            if not proc.name.isdigit():
                continue
            try:
                argv = (proc / "cmdline").read_bytes().split(b"\0")
                cwd = os.readlink(proc / "cwd")
            except OSError:
                continue
            args = [a.decode(errors="replace") for a in argv if a]
            if not any(a.endswith("formwatch.py") for a in args) or not ({"run", "setup"} & set(args)):
                continue
            script = next(a for a in args if a.endswith("formwatch.py"))
            where = Path(script) if os.path.isabs(script) else Path(cwd) / script
            if where.resolve() == self.root / "formwatch.py" and "python" in Path(args[0]).name:
                pids.append(int(proc.name))
        return sorted(pids)

    # ---------------------------------------------------------------- reading
    def platforms(self) -> list[dict]:
        """formwatch's platforms (id, name, kind, login_required, mapper_slug), cached by platforms.yaml's mtime.
        `formwatch.py list --json` when it exists, else the YAML read with formwatch's own interpreter."""
        cfg = self.root / "platforms.yaml"
        if not self.installed() or not cfg.exists():
            return []
        mtime = cfg.stat().st_mtime
        if self._platforms and self._platforms[0] == mtime:
            return self._platforms[1]
        out = self._run_py([str(self.root / "formwatch.py"), "list", "--json"])
        try:
            plats = json.loads(out)
        except (json.JSONDecodeError, TypeError):
            code = ("import json,sys,yaml\n"
                    "c=yaml.safe_load(open(sys.argv[1]))\n"
                    "print(json.dumps([{'id':k,'name':v.get('name',k),'kind':v.get('kind','form'),"
                    "'login_required':bool(v.get('login_required')),'mapper_slug':v.get('mapper_slug',k),"
                    "'url':v.get('url','')} for k,v in (c.get('platforms') or {}).items()]))")
            out = self._run_py(["-c", code, str(cfg)])
            try:
                plats = json.loads(out)
            except (json.JSONDecodeError, TypeError):
                plats = []
        self._platforms = (mtime, plats)
        return plats

    def _run_py(self, args: list[str]) -> str | None:
        try:
            proc = subprocess.run([str(self.python), *args], cwd=self.root, capture_output=True, text=True,  # noqa: S603
                                  timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return proc.stdout if proc.returncode == 0 else None

    def snapshots(self) -> dict[str, dict]:
        out = {}
        for path in sorted((self.data / "snapshots").glob("*.json")):
            try:
                snap = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            entry = {k: snap[k] for k in SNAPSHOT_KEYS if k in snap}
            entry["fields"] = len(snap.get("fields") or {})
            entry["links"] = len(snap.get("links") or [])
            out[path.stem] = entry
        return out

    def history(self) -> dict:
        return self._json(self.data / "history" / "index.json") or {}

    def changes(self, limit: int = 200) -> list[dict]:
        path = self.data / "changes.csv"
        if not path.exists():
            return []
        with path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        return rows[-limit:][::-1]

    def progress(self, log_lines: int = 40) -> dict:
        prog = self._json(self.data / "progress.json")
        pids = self.running()
        if prog and prog.get("state") == "running" and prog.get("pid") not in pids:
            prog["state"] = "interrupted"  # the process is gone without writing its end state
        return {"progress": prog, "running": pids, "log": self.log_tail(log_lines)}

    def log_tail(self, n: int) -> list[str]:
        path = self.data / "run.log"
        if not path.exists():
            return []
        with path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - 64 * 1024))
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
        return lines[-n:]

    @staticmethod
    def _json(path: Path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def overview(self) -> dict:
        return {"installed": self.installed(), "root": str(self.root), "platforms": self.platforms(),
                "snapshots": self.snapshots(), "history": self.history(), "changes": self.changes(),
                **self.progress()}

    # ---------------------------------------------------------------- actions
    def start(self, ids: list[str], sessions_only: bool = False) -> int:
        if not self.installed():
            raise FormwatchError(503, f"formwatch is not installed in {self.root} (no .venv)")
        if self.running():
            raise FormwatchError(409, "A formwatch run is already in progress: the browser profile can only be used once.")
        known = {p["id"] for p in self.platforms()}
        bad = [i for i in ids if not isinstance(i, str) or not ID_RE.match(i) or i not in known]
        if bad or not ids:
            raise FormwatchError(400, f"unknown platform ids: {bad}" if bad else "choose at least one platform")
        args = [str(self.python), "formwatch.py", "run", "-p", ",".join(ids)]
        if sessions_only:
            args.append("--sessions-only")
        self.data.mkdir(exist_ok=True)
        with (self.data / "run.log").open("a", encoding="utf-8") as log:
            log.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] editor: {' '.join(args[1:])}\n")
            log.flush()
            proc = subprocess.Popen(args, cwd=self.root, stdout=log, stderr=subprocess.STDOUT,  # noqa: S603
                                    stdin=subprocess.DEVNULL, start_new_session=True)
        return proc.pid

    def stop(self) -> list[int]:
        pids = self.running()
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        return pids

    def diff(self, platform: str, a: str, b: str):
        """formwatch's own diff of two archived versions of a platform's capture."""
        versions = {v.get("file") for v in self.history().get(platform, [])}
        if not ID_RE.match(platform) or a not in versions or b not in versions:
            raise FormwatchError(400, "unknown platform or version")
        base = self.data / "history"
        out = self._run_py([str(self.root / "formwatch.py"), "diff", str(base / a), str(base / b), "--json"])
        if out is None:
            raise FormwatchError(501, "this formwatch has no diff command yet")
        return json.loads(out)

    def history_file(self, path: str) -> tuple[bytes, str, str]:
        """An archived file (JSON, screenshot, page copy) named in data/history/index.json: (bytes, type, name)."""
        known = {f for group in self.history().values() for versions in group.values()
                 for v in versions for f in v.get("files", {}).values()}
        if path not in known:
            raise FormwatchError(404, "no such archived file")
        target = (self.data / "history" / path).resolve()
        if not target.is_relative_to(self.data / "history"):
            raise FormwatchError(404, "no such archived file")
        body = target.read_bytes()
        name = target.name
        if name.endswith(".gz"):
            body, name = gzip.decompress(body), name.removesuffix(".gz")
        types = {".png": "image/png", ".json": "application/json", ".txt": "text/plain; charset=utf-8",
                 ".pdf": "application/pdf", ".mhtml": "multipart/related", ".html": "text/html; charset=utf-8"}
        return body, types.get(Path(name).suffix, "application/octet-stream"), name

    def sync(self, data_file: Path) -> dict:
        proc = subprocess.run(  # noqa: S603 (fixed local script)
            [sys.executable, str(TOOLS / "formwatch_sync.py"), "--file", str(data_file),
             "--snapshots", str(self.data / "snapshots")],
            capture_output=True, text=True, timeout=120, check=False)
        return {"ok": proc.returncode == 0, "output": proc.stdout + proc.stderr}
