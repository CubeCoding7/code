#!/usr/bin/env python3
"""One-command local demo: website + desktop runner."""
import logging
import threading
import webbrowser
from wsgiref.simple_server import make_server

from common import (DEFAULT_URL, SERVER_CONFIG, RUNNER_CONFIG, entry_link,
                    initialize, read_settings)
from runner import Runner
from server import QuietHandler, create_app


def main():
    if not SERVER_CONFIG.exists() and not RUNNER_CONFIG.exists():
        initialize()
    server_config = read_settings(SERVER_CONFIG, "server")
    runner_config = read_settings(RUNNER_CONFIG, "runner")
    if server_config["base_url"] != DEFAULT_URL or runner_config["base_url"] != DEFAULT_URL:
        raise ValueError("demo.py uses localhost. For hosted settings, run server.py and runner.py separately.")
    if server_config["runner_key"] != runner_config["runner_key"]:
        raise ValueError("The runner keys in the two settings files must match.")
    with make_server("127.0.0.1", 8765, create_app(server_config), handler_class=QuietHandler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        link = entry_link(server_config)
        print("Test website is ready. Enter 12345; a second tab should contain 54321.")
        print("Private test link:", link)
        print("Keep this terminal open. Ctrl+C stops both programs.")
        try:
            if not webbrowser.open_new_tab(link):
                print("Open the private test link above in your browser.")
            Runner(runner_config).run()
        except KeyboardInterrupt:
            print("\nDemo stopped.")
        finally:
            server.shutdown()
            thread.join(timeout=5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
