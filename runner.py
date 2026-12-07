#!/usr/bin/env python3
"""Run in your Linux desktop session. Polls the site and opens its /code page."""
import argparse
import json
import logging
import os
import time
import webbrowser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from common import ROOT, RUNNER_CONFIG, is_code, read_settings

log = logging.getLogger("runner")


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never carry the runner's authorization to a redirected destination.
        return None


class VerifyBrowser:
    """Visible, persistent browser automation restricted to this site's /verify page."""

    def __init__(self, config):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise RuntimeError(
                "Browser automation requires Playwright. Install requirements-runner.txt "
                "and run: python3 -m playwright install chromium"
            ) from error
        self._sync_playwright = sync_playwright
        self.base_url = config["base_url"]
        self.profile_dir = Path(os.environ.get("RELAY_BROWSER_PROFILE", ROOT / ".browser-profile"))
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = None
        self.context = None
        self.page = None
        self._launch()

    def _launch(self):
        if self._playwright is None:
            self._playwright = self._sync_playwright().start()
        executable = os.environ.get("RELAY_BROWSER_EXECUTABLE")
        options = {
            "user_data_dir": str(self.profile_dir),
            "headless": os.environ.get("RELAY_BROWSER_HEADLESS") == "1",
        }
        if executable:
            options["executable_path"] = executable
        try:
            self.context = self._playwright.chromium.launch_persistent_context(**options)
        except Exception:
            self._playwright.stop()
            self._playwright = None
            raise
        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        for extra_page in self.context.pages[1:]:
            extra_page.close()

    def _restart(self):
        if self.context is not None:
            try:
                self.context.close()
            except Exception:
                pass
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
        self.context = None
        self.page = None
        self._playwright = None
        self._launch()

    def _ensure_open(self):
        try:
            if self.context is None or not self.context.pages:
                self._restart()
            else:
                self.page = self.context.pages[0]
                for extra_page in self.context.pages[1:]:
                    extra_page.close()
        except Exception:
            self._restart()

    def fill(self, code):
        for attempt in range(2):
            try:
                self._ensure_open()

                self.page.goto(
                    "http://localhost:8081",
                    wait_until="domcontentloaded",
                    timeout=30000
                )

                field = self.page.locator("#otp1")
                field.wait_for(state="visible", timeout=15000)
                field.focus()

                field.evaluate("""element => {
                    const clipboard = new DataTransfer();
                    clipboard.setData("text/plain", "12345");

                    element.dispatchEvent(new ClipboardEvent("paste", {
                        clipboardData: clipboard,
                        bubbles: true,
                        cancelable: true
                    }));
                }""")

                self.page.bring_to_front()

                return True
            except Exception as error:
                message = str(error).lower()

                if attempt == 0 and ("closed" in message or "disconnected" in message):
                    self._restart()
                    continue

                raise RuntimeError(f"Browser automation failed: {error}") from error

        def close(self):
        if self.context is not None:
            try:
                self.context.close()
            except Exception:
                pass
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass


class Runner:
    def __init__(self, config, open_tab=None, fill_verify=None):
        self.config = config
        self.open_tab = open_tab or webbrowser.open_new_tab
        self.fill_verify = fill_verify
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
        if self.fill_verify:
            if not self.fill_verify(reversed_code):
                raise RuntimeError("Browser automation could not fill the verification field.")
        else:
            # Destination is fixed to this installation's /code page.
            # The code is a URL fragment, which is not sent in the HTTP request.
            destination = self.config["base_url"] + "/code#" + urlencode({"value": reversed_code})
            if not self.open_tab(destination):
                raise RuntimeError("Could not open the browser. Run this in your Linux desktop session.")
        self.pending_ack = {"id": job["id"], "receipt": job["receipt"]}
        self.ack()
        log.info("Opened %s with the reversed test digits.",
                 "/verify" if self.fill_verify else "/code")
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
    parser.add_argument("--automate", action="store_true",
                        help="Fill this website's /verify field with Playwright")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    browser = None
    try:
        config = read_settings(args.config, "runner")
        runner = Runner(config)
        if args.automate:
            browser = VerifyBrowser(config)
            runner.fill_verify = browser.fill
        runner.run()
    except KeyboardInterrupt:
        print("\nRunner stopped.")
    except (FileNotFoundError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")
    finally:
        if browser is not None:
            browser.close()
