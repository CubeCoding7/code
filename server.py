#!/usr/bin/env python3
"""Two test pages and a small authenticated job queue (WSGI)."""
import argparse
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from http import HTTPStatus
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

from common import ROOT, is_code, server_settings

TTL_SECONDS = 600
LEASE_SECONDS = 60
MAX_JOBS = 100
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/code": ("code.html", "text/html; charset=utf-8"),
    "/verify": ("verify.html", "text/html; charset=utf-8"),
    "/static/style.css": ("style.css", "text/css; charset=utf-8"),
    "/static/styless.css": ("styless.css", "text/css; charset=utf-8"),
    "/static/entry.js": ("entry.js", "text/javascript; charset=utf-8"),
    "/static/code.js": ("code.js", "text/javascript; charset=utf-8"),
    "/static/index.js": ("index.js", "text/javascript; charset=utf-8"),
    "/img/presents.png": ("img/presents.png", "image/png"),
    "/img/logo.png": ("img/logo.png", "image/png"),
    "/img/bg-repeat.svg": ("img/bg-repeat.svg", "image/svg+xml"),
    "/cool.html": ("cool.html", "text/html; charset=utf-8"),
    "/static/cool.html": ("cool.html", "text/html; charset=utf-8"),
}


class HTTPError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class JobStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, code TEXT NOT NULL, created REAL NOT NULL,
                lease TEXT, lease_until REAL NOT NULL DEFAULT 0,
                attempts INTEGER NOT NULL DEFAULT 0)""")
        self.path.chmod(0o600)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def clean(db, now):
        db.execute("DELETE FROM jobs WHERE created < ? OR (attempts >= 3 AND lease_until <= ?)",
                   (now - TTL_SECONDS, now))

    def put(self, code, job_id):
        now = time.time()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.clean(db, now)
            old = db.execute("SELECT code FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if old:
                if old["code"] != code:
                    raise HTTPError(409, "This request ID is already in use.")
                return
            if db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] >= MAX_JOBS:
                raise HTTPError(429, "The queue is full. Start the PC runner, then try again.")
            db.execute("INSERT INTO jobs (id, code, created) VALUES (?, ?, ?)",
                       (job_id, code, now))

    def claim(self):
        now = time.time()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.clean(db, now)
            row = db.execute("SELECT id, code FROM jobs WHERE lease_until <= ? AND attempts < 3 ORDER BY created LIMIT 1",
                             (now,)).fetchone()
            if not row:
                return None
            receipt = secrets.token_urlsafe(24)
            db.execute("UPDATE jobs SET lease = ?, lease_until = ?, attempts = attempts + 1 WHERE id = ?",
                       (receipt, now + LEASE_SECONDS, row["id"]))
            return {"id": row["id"], "code": row["code"], "receipt": receipt}

    def ack(self, job_id, receipt):
        with self.connect() as db:
            row = db.execute("SELECT lease FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row and not hmac.compare_digest((row["lease"] or "").encode(), receipt.encode()):
                raise HTTPError(409, "This job lease has changed.")
            db.execute("DELETE FROM jobs WHERE id = ?", (job_id,))


def json_body(env):
    if env.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPError(415, "Use application/json.")
    try:
        size = int(env.get("CONTENT_LENGTH", "0"))
    except ValueError:
        raise HTTPError(400, "Invalid request length.")
    if size < 1 or size > 1024:
        raise HTTPError(413, "Request must contain 1–1024 bytes.")
    try:
        data = json.loads(env["wsgi.input"].read(size))
    except (ValueError, UnicodeError):
        raise HTTPError(400, "Invalid JSON.")
    if not isinstance(data, dict):
        raise HTTPError(400, "Use a JSON object.")
    return data


def authorize(env, secret):
    supplied = env.get("HTTP_AUTHORIZATION", "")
    if not hmac.compare_digest(supplied.encode(), ("Bearer " + secret).encode()):
        raise HTTPError(401, "The test key is missing or incorrect.")


def valid_id(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f-]{36}", value) is not None


def create_app(config=None, db_path=None):
    config = config if config is not None else server_settings()
    jobs = JobStore(db_path or os.environ.get("RELAY_DB_PATH") or ROOT / "data" / "jobs.sqlite3")

    def route(env):
        path, method = env.get("PATH_INFO", "/"), env["REQUEST_METHOD"]
        if path == "/healthz" and method in ("GET", "HEAD"):
            with jobs.connect() as db:
                db.execute("SELECT 1 FROM jobs LIMIT 1").fetchone()
            return 200, {"status": "ok"}, None
        if path in ASSETS and method in ("GET", "HEAD"):
            name, content_type = ASSETS[path]
            return 200, (ROOT / "web" / name).read_bytes(), content_type
        if path not in ("/api/jobs", "/api/claim", "/api/ack"):
            raise HTTPError(404, "Page not found.")
        if method != "POST":
            raise HTTPError(405, "Use POST.")
        origin = env.get("HTTP_ORIGIN")
        if origin and origin != config["https://drawnames.com"]:
            raise HTTPError(403, "Origin does not match the configured website.")
        authorize(env, config["submit_key"] if path == "/api/jobs" else config["runner_key"])
        data = json_body(env)
        if path == "/api/jobs":
            if set(data) != {"code", "request_id"}:
                raise HTTPError(400, "Send a five-digit code and a request ID.")
            code = data.get("code")
            if not is_code(code):
                raise HTTPError(400, "Enter exactly five ASCII digits.")
            job_id = data.get("request_id")
            if not valid_id(job_id):
                raise HTTPError(400, "A valid request ID is required.")
            jobs.put(code, job_id)
            return 202, {"id": job_id, "status": "queued"}, None
        if path == "/api/claim":
            return 200, {"job": jobs.claim()}, None
        if not valid_id(data.get("id")) or not isinstance(data.get("receipt"), str):
            raise HTTPError(400, "Invalid acknowledgement.")
        jobs.ack(data["id"], data["receipt"])
        return 200, {"status": "acknowledged"}, None

    def app(env, start_response):
        try:
            status, body, content_type = route(env)
        except HTTPError as error:
            status, body, content_type = error.status, {"error": error.message}, None
        except sqlite3.Error:
            status, body, content_type = 503, {"error": "Queue unavailable. Please try again."}, None
        if content_type is None:
            content_type = "application/json; charset=utf-8"
            body = json.dumps(body).encode()
        headers = [
            ("Content-Type", content_type), ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"),
            ("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"),
        ]
        start_response(f"{status} {HTTPStatus(status).phrase}", headers)
        return [b"" if env["REQUEST_METHOD"] == "HEAD" else body]

    return app


class QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        pass  # Avoid a line of output for every two-second poll.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local development server. For hosting, see README.md.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        application = create_app()
    except (FileNotFoundError, ValueError) as error:
        parser.exit(1, f"{error}\nRun python3 setup.py first.\n")
    with make_server("127.0.0.1", args.port, application, handler_class=QuietHandler) as server:
        print(f"Local website: http://127.0.0.1:{args.port} (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
