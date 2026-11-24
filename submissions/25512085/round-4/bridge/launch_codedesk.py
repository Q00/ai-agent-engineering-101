#!/usr/bin/env python3
"""Keep the operator's launcher/credentials unchanged; route its loop through our runner."""

import argparse
import os
from pathlib import Path
import sys


OLD_ENTRY = "scripts/round4/agent_kit.py"
NEW_ENTRY = "submissions/25512085/round-4/bridge/run_agent.py"


def route_launcher(source):
    if source.count(OLD_ENTRY) != 1:
        raise ValueError("Expected exactly one shared-kit entry point; launcher unchanged.")
    if "\x00" in source:
        raise ValueError("Invalid launcher text.")
    return source.replace(OLD_ENTRY, NEW_ENTRY, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path.home() / "run_round4.sh")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        if not (Path(__file__).resolve().parent / "run_agent.py").is_file():
            raise ValueError("Code desk runner is missing.")
        if args.source.stat().st_size > 65536:
            raise ValueError("Launcher exceeds the supported size.")
        routed = route_launcher(args.source.read_text(encoding="utf-8")).encode("utf-8")
    except (OSError, UnicodeError, ValueError):
        raise SystemExit("Launcher preflight failed; no process was started.") from None
    if args.check:
        print("Launcher preflight passed; source and credentials were not changed.")
        return
    if sys.platform != "linux":
        raise SystemExit("This launcher is for the Linux VM only.")
    # A pipe, not argv, environment additions, logs or a copied script: no credential persistence.
    # Fork a bounded pipe writer so a long source cannot deadlock before bash reads it.
    read_fd, write_fd = os.pipe()
    child = os.fork()
    if child == 0:
        os.close(read_fd)
        try:
            with os.fdopen(write_fd, "wb") as stream:
                stream.write(routed)
        finally:
            os._exit(0)
    os.close(write_fd)
    os.dup2(read_fd, 0)
    if read_fd != 0:
        os.close(read_fd)
    os.execv("/bin/bash", ["bash", "-s"])


if __name__ == "__main__":
    main()
