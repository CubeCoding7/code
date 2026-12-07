"""Standard-library tests: python3 -m unittest discover -s tests -v"""
import json
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen
from wsgiref.simple_server import make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import base_url
from runner import Runner
from server import JobStore, QuietHandler, create_app


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "jobs.sqlite3"
        self.config = {"base_url": "http://127.0.0.1", "submit_key": "s" * 43, "runner_key": "r" * 43}
        self.httpd = make_server("127.0.0.1", 0, create_app(self.config, self.db), handler_class=QuietHandler)
        self.config["base_url"] += f":{self.httpd.server_port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.opened = []
        self.runner = Runner(self.config, lambda url: self.opened.append(url) or True)

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()
        self.temp.cleanup()

    def post(self, path, payload, key=None, origin=None):
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + (key or self.config["submit_key"])}
        if origin:
            headers["Origin"] = origin
        request = Request(self.config["base_url"] + path, data=json.dumps(payload).encode(), headers=headers)
        with urlopen(request, timeout=5) as response:
            return json.load(response)

    def submit(self, code, job_id=None):
        return self.post("/api/jobs", {"code": code, "request_id": job_id or str(uuid.uuid4())})

    def test_end_to_end_reversal_and_zeros(self):
        for code, expected in [("12345", "54321"), ("12000", "00021"), ("00123", "32100"), ("00000", "00000")]:
            with self.subTest(code=code):
                self.submit(code)
                self.assertTrue(self.runner.step())
                destination = urlsplit(self.opened[-1])
                self.assertEqual(destination.path, "/code")
                self.assertEqual(destination.query, "")
                self.assertEqual(parse_qs(destination.fragment)["value"], [expected])
                self.assertFalse(self.runner.step())

    def test_invalid_values_are_rejected(self):
        for value in [12345, "1234", "123456", "ab123", " 12345", "١٢٣٤٥", "12345\n", None]:
            with self.subTest(value=value):
                with self.assertRaises(HTTPError) as raised:
                    self.submit(value)
                self.assertEqual(raised.exception.code, 400)
        self.assertFalse(self.runner.step())

    def test_separate_keys_and_origin(self):
        for path, key, expected in [("/api/jobs", self.config["runner_key"], 401),
                                    ("/api/claim", self.config["submit_key"], 401)]:
            with self.assertRaises(HTTPError) as raised:
                self.post(path, {}, key=key)
            self.assertEqual(raised.exception.code, expected)
        with self.assertRaises(HTTPError) as raised:
            self.post("/api/jobs", {"code": "12345", "request_id": str(uuid.uuid4())}, origin="https://other.invalid")
        self.assertEqual(raised.exception.code, 403)

    def test_duplicate_request_while_queued(self):
        job_id = str(uuid.uuid4())
        self.submit("12345", job_id)
        self.submit("12345", job_id)
        self.runner.step()
        self.runner.step()
        self.assertEqual(len(self.opened), 1)

    def test_lease_recovery_and_expiration(self):
        self.submit("12000")
        first = self.runner.post("/api/claim", {})["job"]
        self.assertIsNone(self.runner.post("/api/claim", {})["job"])
        store = JobStore(self.db)
        with store.connect() as db:
            db.execute("UPDATE jobs SET lease_until = 0")
        next_claim = self.runner.post("/api/claim", {})["job"]
        self.assertEqual(first["id"], next_claim["id"])
        self.assertNotEqual(first["receipt"], next_claim["receipt"])
        with store.connect() as db:
            db.execute("UPDATE jobs SET created = ?", (time.time() - 601,))
        self.assertIsNone(self.runner.post("/api/claim", {})["job"])

    def test_lost_ack_does_not_reopen_while_runner_stays_running(self):
        self.submit("12345")
        original_post = self.runner.post
        failed = False

        def flaky_post(path, data):
            nonlocal failed
            if path == "/api/ack" and not failed:
                failed = True
                raise URLError("simulated temporary disconnect")
            return original_post(path, data)

        self.runner.post = flaky_post
        with self.assertRaises(URLError):
            self.runner.step()
        self.runner.step()
        self.runner.step()
        self.assertEqual(len(self.opened), 1)

    def test_failed_browser_open_leaves_job_for_retry(self):
        self.submit("12345")
        self.runner.open_tab = lambda url: False
        with self.assertRaises(RuntimeError):
            self.runner.step()
        with JobStore(self.db).connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)

    def test_automation_fills_verify_without_opening_code_page(self):
        self.submit("12345")
        filled = []
        self.runner.fill_verify = lambda code: filled.append(code) or True
        self.assertTrue(self.runner.step())
        self.assertEqual(filled, ["54321"])
        self.assertEqual(self.opened, [])

    def test_pages_and_headers(self):
        expected = {
            "/": (b"drawnames", b'id="continueBtn"', b'"/static/index.js"'),
            "/code": (b'id="reversed-code"',),
            "/verify": (b'id="verify-code"', b"Browser automation target"),
            "/static/index.js": (b"/api/jobs", b'const VALID_CODE = "11111"',
                                  b"lastAutoSubmittedCode", b"submitCode()",
                                  b"https://drawnames.com/", b"sentCodes"),
            "/static/entry.js": (b"const code = boxes.map",),
            "/static/code.js": (b"/^[0-9]{5}$/",),
            "/static/style.css": (b".nav-right", b".code-row", b"/img/bg-repeat.svg", b"--font-body"),
            "/img/bg-repeat.svg": (b"<svg",),
        }
        for path, markers in expected.items():
            with urlopen(self.config["base_url"] + path) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
                body = response.read().decode()
                for marker in markers:
                    self.assertIn(marker.decode(), body)
                self.assertNotIn(self.config["runner_key"], body)

    def test_url_settings(self):
        self.assertEqual(base_url("https://example.com/"), "https://example.com")
        for value in ["javascript:alert(1)", "http://example.com", "https://u:p@example.com", "https://example.com/other", "https://example.com?q=1"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                base_url(value)

    def test_queue_survives_server_app_recreation(self):
        self.submit("12345")
        store = JobStore(self.db)
        self.assertEqual(store.claim()["code"], "12345")


if __name__ == "__main__":
    unittest.main()
