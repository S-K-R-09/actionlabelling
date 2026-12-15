"""Local web server for the labelling UI: JSON API + media with HTTP Range support.

Browsers fetch <video> sources with Range requests; without 206 Partial Content
responses, seeking does not work (Chrome refuses to seek a non-range resource).
"""
from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .labels import load_doc, save_doc, validate, normalise, export, frame_labels
from .metrics import compare
from .media import read_signals
from .project import Project, safe_name

UI = Path(__file__).with_name("ui.html")
RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


def make_handler(prj: Project, annotator: str, lock: threading.Lock):
    class H(BaseHTTPRequestHandler):
        server_version = "actlabel/0.1"

        def log_message(self, *a):
            pass

        def _json(self, code: int, obj) -> None:
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def _media(self, p: Path) -> None:
            if not p.is_file():
                return self._json(404, {"error": "not found"})
            size = p.stat().st_size
            ctype = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".json": "application/json"}.get(p.suffix, "application/octet-stream")
            rng = self.headers.get("Range")
            start, end = 0, size - 1
            m = RANGE_RE.match(rng or "")
            if m:
                a, b = m.groups()
                if a == "" and b:          # suffix range: last b bytes
                    start, end = max(0, size - int(b)), size - 1
                else:
                    start = int(a or 0)
                    end = min(size - 1, int(b)) if b else size - 1
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    return self.end_headers()
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            if self.command == "HEAD":
                return
            with open(p, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        return  # browsers cancel range requests all the time
                    left -= len(chunk)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            u = urlparse(self.path)
            parts = [unquote(x) for x in u.path.strip("/").split("/") if x]
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            who = safe_name(q.get("annotator", annotator))
            if not parts or parts[0] in ("index.html", "ui"):
                b = UI.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                return self.wfile.write(b)
            if parts[:2] == ["api", "export"]:
                fmt = q.get("format", "json")
                try:
                    return self._json(200, {"text": export(prj, who, fmt), "validation": {e: validate(prj, normalise(load_doc(prj,e,who))) for e in prj.episode_ids()}})
                except ValueError as e:
                    return self._json(400, {"error": str(e)})
            if parts[:2] == ["api", "agreement"]:
                a, b = safe_name(q.get("a", who)), safe_name(q.get("b", "auto"))
                return self._json(200, {e: compare(frame_labels(load_doc(prj,e,a)), frame_labels(load_doc(prj,e,b)), float(prj.meta(e)["fps"])) for e in prj.episode_ids() if prj.labels_path(a,e).exists() and prj.labels_path(b,e).exists()})
            if parts[:2] == ["api", "project"]:
                return self._json(200, {"name": prj.cfg["project"].get("name"), "labels": prj.labels,
                                        "annotator": annotator, "annotators": prj.annotators(),
                                        "min_segment_frames": prj.cfg["project"]["min_segment_frames"]})
            if parts[:2] == ["api", "episodes"] and len(parts) == 2:
                out = []
                for e in prj.episode_ids():
                    m, d = prj.meta(e), load_doc(prj, e, who)
                    out.append({"id": e, "frames": m["frames"], "fps": m["fps"], "cameras": [c["name"] for c in m["cameras"]],
                                "segments": len(d["segments"]), "status": d.get("status", "todo")})
                return self._json(200, out)
            if parts[:2] == ["api", "episodes"] and len(parts) >= 3:
                eid = safe_name(parts[2])
                if eid not in prj.episode_ids():
                    return self._json(404, {"error": "no such episode"})
                if len(parts) == 3:
                    return self._json(200, {"meta": prj.meta(eid), "labels": load_doc(prj, eid, who)})
                if parts[3] == "signals":
                    m = prj.meta(eid)
                    sig = read_signals(prj.episode_dir(eid) / "signals.csv") if m.get("signals") else {"time": [], "channels": {}}
                    motion = json.loads((prj.episode_dir(eid) / "motion.json").read_text())
                    return self._json(200, {"signals": sig, "motion": motion})
                if parts[3] == "labels" and len(parts) == 5:
                    return self._json(200, load_doc(prj, eid, safe_name(parts[4])))
            if parts[0] == "media" and len(parts) == 3:
                eid, fname = safe_name(parts[1]), safe_name(parts[2])
                return self._media(prj.episode_dir(eid) / fname)
            self._json(404, {"error": "not found"})

        def do_POST(self):
            from .media import ingest, VIDEO_EXT
            from .propose import propose
            import tempfile
            u = urlparse(self.path)
            try:
                if u.path == "/api/upload":
                    q = parse_qs(u.query)
                    name = q.get("name", [""])[0]
                    if not name or Path(name).name != name or Path(name).suffix.lower() not in set(VIDEO_EXT) | {".csv"}:
                        return self._json(400, {"error": "Invalid filename"})
                    n = int(self.headers.get("Content-Length", 0))
                    if not 0 < n <= 2_000_000_000:
                        return self._json(413, {"error": "Invalid upload size"})
                    folder = prj.root / "uploads"
                    folder.mkdir(exist_ok=True)
                    with lock, tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
                        tmp = Path(f.name)
                        while n:
                            chunk = self.rfile.read(min(n, 1048576))
                            if not chunk: break
                            f.write(chunk); n -= len(chunk)
                    if n: tmp.unlink(); raise ValueError("Incomplete upload")
                    tmp.replace(folder / name)
                    return self._json(200, {"uploaded": name})
                if u.path == "/api/ingest":
                    folder = prj.root / "uploads"
                    with lock:
                        eps = ingest(prj, [folder])
                        for e in eps: propose(prj,e)
                    return self._json(200, {"episodes": eps})
                if u.path == "/api/propose":
                    with lock:
                        for e in prj.episode_ids(): propose(prj,e)
                    return self._json(200, {"ok": True})
            except Exception as e:
                return self._json(400, {"error": str(e)})
            return self._json(404, {"error": "not found"})

        def do_PUT(self):
            u = urlparse(self.path)
            parts = [unquote(x) for x in u.path.strip("/").split("/") if x]
            if len(parts) == 4 and parts[:2] == ["api", "episodes"] and parts[3] == "labels":
                eid = safe_name(parts[2])
                if eid not in prj.episode_ids():
                    return self._json(404, {"error": "no such episode"})
                n = int(self.headers.get("Content-Length", 0))
                if n > 5_000_000:
                    return self._json(413, {"error": "too large"})
                try:
                    doc = json.loads(self.rfile.read(n))
                except json.JSONDecodeError:
                    return self._json(400, {"error": "invalid JSON"})
                m = prj.meta(eid)
                doc.update({"episode": eid, "annotator": safe_name(doc.get("annotator") or annotator),
                            "fps": m["fps"], "frames": m["frames"]})
                with lock:
                    try:
                        errs = save_doc(prj, doc)
                    except (KeyError, TypeError, ValueError) as e:
                        return self._json(400, {"error": f"bad document: {e}"})
                saved = not (errs and doc.get("status") == "done")
                return self._json(200 if saved else 422, {"saved": saved, "errors": errs})
            self._json(404, {"error": "not found"})

    return H


def serve(prj: Project, annotator: str, host: str = "127.0.0.1", port: int = 8070) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), make_handler(prj, safe_name(annotator), threading.Lock()))
    httpd.daemon_threads = True
    return httpd
