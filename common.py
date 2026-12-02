"""Shared settings for the test-code demo. Python 3.10+; no packages required."""
import json
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
SERVER_CONFIG = ROOT / ".server.json"
RUNNER_CONFIG = ROOT / ".runner.json"
DEFAULT_URL = "http://127.0.0.1:8765"


def base_url(value):
    if not isinstance(value, str) or any(c.isspace() for c in value):
        raise ValueError("Use a full website address without spaces.")
    p = urlsplit(value)
    if (p.scheme not in ("http", "https") or not p.hostname or p.username
            or p.password or p.query or p.fragment or p.path not in ("", "/")):
        raise ValueError("Use the website root, such as https://your-domain.com.")
    _ = p.port  # Also reject invalid port numbers.
    if p.scheme == "http" and p.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("A hosted website must use HTTPS; HTTP is for localhost only.")
    return f"{p.scheme}://{p.netloc}".rstrip("/")


def is_code(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9]{5}", value) is not None


def read_settings(path, role):
    config = json.loads(Path(path).read_text())
    config["base_url"] = base_url(config["base_url"])
    for field in (("submit_key", "runner_key") if role == "server" else ("runner_key",)):
        if not isinstance(config.get(field), str) or len(config[field]) < 32:
            raise ValueError(f"Missing or invalid {field}; run setup.py first.")
    return config


def private_json(path, data):
    # Exclusive create avoids silently replacing a working installation's keys.
    with Path(path).open("x", encoding="utf-8") as file:
        Path(path).chmod(0o600)
        json.dump(data, file, indent=2)
        file.write("\n")


def initialize(url=DEFAULT_URL):
    url = base_url(url)
    if SERVER_CONFIG.exists() or RUNNER_CONFIG.exists():
        raise FileExistsError("Settings already exist. Edit the existing JSON files to change the address.")
    server = {"base_url": url, "submit_key": secrets.token_urlsafe(32),
              "runner_key": secrets.token_urlsafe(32)}
    private_json(SERVER_CONFIG, server)
    private_json(RUNNER_CONFIG, {"base_url": url, "runner_key": server["runner_key"]})
    return server


def entry_link(config):
    return config["base_url"] + "/#key=" + config["submit_key"]
