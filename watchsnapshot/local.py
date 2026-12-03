"""Incremental refresh and a loopback-only, read-only snapshot viewer."""
import datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import threading

from .contract import ContractError, MAX_BYTES, inspect_snapshot, read_snapshot
from .snapshot import PullError, collect

WEB = Path(__file__).resolve().parent.parent / "web"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/snapshot.js": ("snapshot.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
PRIVATE_MARK = '<meta name="watch-snapshot-mode" content="private">'
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; object-src 'none'; frame-ancestors 'none'")


def private_snapshot(path):
    data = read_snapshot(path, owner_only=True)
    if data["source"] != "garmin":
        raise ContractError("Private sync requires a Garmin snapshot.")
    return data


def refresh(path, end, days, overlap, client_factory, key, *, write):
    if not (1 <= overlap <= days <= 366):
        raise PullError("Invalid rolling window or overlap.")
    first = end - dt.timedelta(days=days - 1)
    prior = private_snapshot(path) if os.path.lexists(path) else None
    cutoff = first
    if prior and not prior["warnings"]:
        old_first = dt.date.fromisoformat(prior["window"]["start"])
        old_end = dt.date.fromisoformat(prior["window"]["end"])
        if old_end > end:
            raise PullError("Snapshot ends in the future. Check the timezone and system clock.")
        if old_first <= first <= old_end:
            cutoff = max(first, min(old_end + dt.timedelta(days=1), end - dt.timedelta(days=overlap - 1)))
    with client_factory(key) as client:
        new = collect(client, cutoff, end)
    if new["warnings"]:
        raise PullError("No usable records in the refresh window. Last good snapshot kept.")
    # Replace successfully fetched dates wholesale, including Garmin deletions/edits.
    # Do not deduplicate on normalized fields: distinct activities can look identical.
    start_str, cutoff_str = first.isoformat(), cutoff.isoformat()
    for field in ("daily", "activities"):
        retained = [] if not prior else [row for row in prior[field] if start_str <= row["date"] < cutoff_str]
        new[field] = sorted([*retained, *new[field]], key=lambda row: row["date"])
    new["window"]["start"] = start_str
    inspect_snapshot(new)
    if len(json.dumps(new, separators=(",", ":")).encode()) + 1 > MAX_BYTES:
        raise PullError("Snapshot exceeds the 5 MiB limit. Use a shorter history window.")
    write(path, new)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # no health data, credentials or client details in access logs

    def respond(self, code, content=b"", kind="text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_GET(self):
        expected = f"127.0.0.1:{self.server.server_port}"
        if (self.headers.get_all("Host") != [expected] or
                self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site") or
                ("Origin" in self.headers and self.headers.get("Origin") != f"http://{expected}")):
            return self.respond(403)
        if self.path == "/api/snapshot":
            try:
                data = private_snapshot(self.server.snapshot_path)
            except (OSError, ContractError):
                return self.respond(503, b"No valid private snapshot available.")
            return self.respond(200, json.dumps(data, separators=(",", ":")).encode(), "application/json")
        if self.path not in ASSETS:
            return self.respond(404)
        name, kind = ASSETS[self.path]
        try:
            content = (WEB / name).read_bytes()
        except OSError:
            return self.respond(404)
        if name == "index.html":
            content = content.replace(b"connect-src 'none'", b"connect-src 'self'").replace(
                b"</head>", PRIVATE_MARK.encode() + b"\n</head>", 1)
        self.respond(200, content, kind)

    do_HEAD = do_GET


def make_server(port, path):
    if not (WEB / "index.html").is_file():
        raise PullError("Web files are missing. Run serve from a complete Watch Snapshot checkout.")
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.snapshot_path = Path(path).expanduser()
    return server


def run(path, port, task=None, interval=3600):
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                task()
                print("Private snapshot refreshed.", file=sys.stderr, flush=True)
            except (PullError, ContractError, OSError, ValueError):
                print("Private sync could not refresh. Check key, permissions or Garmin limits; prior data kept.",
                      file=sys.stderr, flush=True)
            except Exception:
                print("Private sync failed upstream; prior data kept.", file=sys.stderr, flush=True)
            stop.wait(interval)

    with make_server(port, path) as server:
        print(f"Private dashboard: http://127.0.0.1:{server.server_port}/", flush=True)
        if task:
            threading.Thread(target=loop, daemon=True, name="snapshot-refresh").start()
        try:
            server.serve_forever()
        finally:
            stop.set()
