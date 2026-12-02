"""Hosted settings and the same WSGI factory Render starts with Gunicorn."""
import io
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from wsgiref.util import setup_testing_defaults

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import entry_link, read_settings, save_runner_settings, server_settings
from server import create_app


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.env = {
            "RENDER": "true",
            "RENDER_EXTERNAL_URL": "https://test-relay.onrender.com",
            "RELAY_SUBMIT_KEY": "S" * 32 + "+a/b==",
            "RELAY_RUNNER_KEY": "R" * 32 + "/a+b==",
        }

    def test_render_uses_automatic_public_url(self):
        config = server_settings(self.env)
        self.assertEqual(config["base_url"], self.env["RENDER_EXTERNAL_URL"])
        self.assertEqual(config["runner_key"], self.env["RELAY_RUNNER_KEY"])

    def test_custom_domain_overrides_render_url(self):
        self.env["RELAY_BASE_URL"] = "https://my-test-domain.example/"
        self.assertEqual(server_settings(self.env)["base_url"], "https://my-test-domain.example")

    def test_entry_link_preserves_render_base64_key(self):
        link = entry_link(server_settings(self.env))
        decoded = parse_qs(urlsplit(link).fragment)
        self.assertEqual(decoded["key"], [self.env["RELAY_SUBMIT_KEY"]])
        self.assertNotIn(self.env["RELAY_RUNNER_KEY"], link)

    def test_hosted_settings_fail_when_incomplete_or_keys_match(self):
        for field in ("RELAY_SUBMIT_KEY", "RELAY_RUNNER_KEY", "RENDER_EXTERNAL_URL"):
            with self.subTest(field=field):
                missing = dict(self.env)
                del missing[field]
                with self.assertRaises(ValueError):
                    server_settings(missing)
        self.env["RELAY_RUNNER_KEY"] = self.env["RELAY_SUBMIT_KEY"]
        with self.assertRaises(ValueError):
            server_settings(self.env)

    def test_pc_config_is_private_and_replaces_only_its_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / ".runner.json"
            save_runner_settings(self.env["RENDER_EXTERNAL_URL"], self.env["RELAY_RUNNER_KEY"], target)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("submit_key", json.loads(target.read_text()))
            next_key = "N" * 43
            save_runner_settings("https://new-relay.onrender.com", next_key, target)
            self.assertEqual(read_settings(target, "runner")["runner_key"], next_key)
            self.assertEqual(list(Path(temporary).iterdir()), [target])

    def test_factory_uses_environment_and_configured_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.env["RELAY_DB_PATH"] = str(Path(temporary) / "persistent" / "jobs.sqlite3")
            with patch.dict(os.environ, self.env, clear=True):
                app = create_app()

            def request(path, method="GET", data=None, key=None):
                env = {}
                setup_testing_defaults(env)
                body = json.dumps(data).encode() if data is not None else b""
                env.update({"PATH_INFO": path, "REQUEST_METHOD": method,
                            "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(body)),
                            "wsgi.input": io.BytesIO(body),
                            "HTTP_ORIGIN": self.env["RENDER_EXTERNAL_URL"]})
                if key:
                    env["HTTP_AUTHORIZATION"] = "Bearer " + key
                seen = []
                raw = b"".join(app(env, lambda status, headers: seen.append(status)))
                return seen[0], json.loads(raw) if raw else None

            self.assertEqual(request("/healthz"), ("200 OK", {"status": "ok"}))
            self.assertEqual(request("/healthz", "HEAD"), ("200 OK", None))
            result = request("/api/jobs", "POST", {"code": "12000", "request_id": str(uuid.uuid4())}, self.env["RELAY_SUBMIT_KEY"])
            self.assertEqual(result[0], "202 Accepted")
            claim = request("/api/claim", "POST", {}, self.env["RELAY_RUNNER_KEY"])
            self.assertEqual(claim[1]["job"]["code"], "12000")
            self.assertTrue(Path(self.env["RELAY_DB_PATH"]).is_file())


if __name__ == "__main__":
    unittest.main()
