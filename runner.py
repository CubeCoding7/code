#!/usr/bin/env python3
"""Run in your Linux desktop session. Polls the site and opens its /code page."""
import argparse
import json
import logging
import time
import webbrowser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from common import RUNNER_CONFIG, is_code, read_settings

log = logging.getLogger("runner")


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never carry the runner's authorization to a redirected destination.
        return None


class Runner:
    def __init__(self, config, open_tab=None):
        self.config = config
        self.open_tab = open_tab or webbrowser.open_new_tab
        self.http = build_opener(NoRedirects())
        self.pending_ack = None

    def post(self, path, data):
        request = Request(self.config["base_url"] + path, data=json.dumps(data).encode(),
                          headers={"Content-Type": "application/json",
                                   "Authorization": "Bearer " + self.config["runner_key"]},
                          method="POST")
        with self.http.open(request, timeout=10) as response:
            if response.headers.get_content_type() != "application/json":
                raise ValueError("Website is starting or returned an unexpected page.")
            raw = response.read(4097)
            if len(raw) > 4096:
                raise ValueError("Unexpectedly large server response.")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError("Unexpected server response.")
            return result

    def ack(self):
        if not self.pending_ack:
            return
        try:
            self.post("/api/ack", self.pending_ack)
        except HTTPError as error:
            if error.code == 409:
                # Another runner claimed it after this lease expired.
                self.pending_ack = None
            raise
        self.pending_ack = None

    def step(self):
        if self.pending_ack:
            self.ack()
            return False
        job = self.post("/api/claim", {}).get("job")
        if not job:
            return False
        if (not isinstance(job, dict) or not is_code(job.get("code"))
                or not isinstance(job.get("id"), str)
                or not isinstance(job.get("receipt"), str)):
            raise ValueError("Server sent an invalid test job.")
        reversed_code = job["code"][::-1]
        # Destination is fixed to this installation's /code page.
        # The code is a URL fragment, which is not sent in the HTTP request.
        destination = self.config["base_url"] + "/code#" + urlencode({"value": reversed_code})
        if not self.open_tab(destination):
            raise RuntimeError("Could not open the browser. Run this in your Linux desktop session.")
        self.pending_ack = {"id": job["id"], "receipt": job["receipt"]}
        self.ack()
        log.info("Opened /code with the reversed test digits.")
        return True

    def run(self, interval=2):
        log.info("Listening for test codes. Keep this program running; Ctrl+C stops it.")
        while True:
            try:
                self.step()
            except HTTPError as error:
                if error.code in (401, 403):
                    raise RuntimeError("Runner key or website settings do not match the server.") from error
                log.warning("Server returned HTTP %s; retrying shortly.", error.code)
            except (URLError, OSError, ValueError, RuntimeError) as error:
                log.warning("%s Retrying shortly.", error)
            time.sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=RUNNER_CONFIG)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        Runner(read_settings(args.config, "runner")).run()
    except KeyboardInterrupt:
        print("\nRunner stopped.")
    except (FileNotFoundError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")
