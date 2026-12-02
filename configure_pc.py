#!/usr/bin/env python3
"""Connect this Linux PC to your hosted test site. No third-party packages needed."""
from getpass import getpass
from common import entry_link, save_runner_settings, validate_settings


def main():
    print("Connect this PC to your Render website.")
    print("This updates .runner.json beside this script. Key input is hidden.")
    url = input("Render website URL (https://...onrender.com): ").strip()
    runner_key = getpass("Paste RELAY_RUNNER_KEY from Render's Environment settings: ").strip()
    submit_key = getpass("Paste RELAY_SUBMIT_KEY to generate your laptop's private link: ").strip()
    config = validate_settings({"base_url": url, "runner_key": runner_key,
                                "submit_key": submit_key}, "server")
    save_runner_settings(config["base_url"], config["runner_key"])
    print("\nPC configured. Start it with: python3 runner.py")
    print("\nBookmark this private test link on your laptop:")
    print(entry_link(config))
    print("\nOnly the runner key is saved on this PC. Keep the private test link for future use.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, EOFError) as error:
        raise SystemExit(str(error))
    except KeyboardInterrupt:
        raise SystemExit("\nSetup cancelled.")
