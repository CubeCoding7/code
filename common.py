"""Shared settings for the test-code demo. Python 3.10+; no packages required."""
import json
import os
import re
import secrets
import tempfile
from pathlib import Path
from urllib.parse import urlencode, urlsplit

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


def validate_settings(config, role):
    config = dict(config)
    config["base_url"] = base_url(config["base_url"])
    for field in (("submit_key", "runner_key") if role == "server" else ("runner_key",)):
        value = config.get(field)
        if (not isinstance(value, str) or len(value) < 32 or not value.isascii()
                or any(not 33 <= ord(character) <= 126 for character in value)):
            raise ValueError(f"Missing or invalid {field}; use the complete generated key.")
    if role == "server" and config["submit_key"] == config["runner_key"]:
        raise ValueError("Use different submit and runner keys.")
    return config


def read_settings(path, role):
    return validate_settings(json.loads(Path(path).read_text()), role)


def server_settings(environ=None):
    env = os.environ if environ is None else environ
    hosted = env.get("RENDER") == "true" or any(
        key in env for key in ("RELAY_BASE_URL", "RELAY_SUBMIT_KEY", "RELAY_RUNNER_KEY"))
    if not hosted:
        return read_settings(SERVER_CONFIG, "server")
    # Render provides its public HTTPS URL automatically. A custom domain can override it.
    return validate_settings({
        "base_url": env.get("RELAY_BASE_URL") or env.get("RENDER_EXTERNAL_URL"),
        "submit_key": env.get("RELAY_SUBMIT_KEY"),
        "runner_key": env.get("RELAY_RUNNER_KEY"),
    }, "server")


def save_runner_settings(url, key, path=RUNNER_CONFIG):
    config = validate_settings({"base_url": url, "runner_key": key}, "runner")
    target = Path(path)
    # Replace only the chosen runner settings, with owner-only file permissions.
    fd, temporary = tempfile.mkstemp(prefix=".runner-", suffix=".json", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump(config, output, indent=2)
            output.write("\n")
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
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
    return config["base_url"] + "/#" + urlencode({"key": config["submit_key"]})
