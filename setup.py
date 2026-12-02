#!/usr/bin/env python3
"""Create this demo's private settings. This is not a pip installer."""
import argparse
from common import DEFAULT_URL, entry_link, initialize

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL,
                        help="Website root; default is the local demo address")
    args = parser.parse_args()
    try:
        config = initialize(args.url)
    except (ValueError, FileExistsError) as error:
        parser.exit(1, f"{error}\n")
    print("Settings created. Use this private test link to enter a code:")
    print(entry_link(config))
