"""Retry a public card timeout during shop startup through ensure.sh."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

from scoring import deploy_lock


WATCH_SECONDS = 120
POLL_SECONDS = 2
RETRY_DELAY_SECONDS = 30
MAX_RETRIES = 2
GENERATION_FILE = ".shop-start-generation"


def config_digest(home):
    return hashlib.sha256((home / "agent" / "agent.json").read_bytes()).hexdigest()


def record(meta, event, version, **evidence):
    row = {"ts": int(time.time()), "event": event, "version": version, **evidence}
    with (meta / "startup-retry.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def log_position(home):
    try:
        info = (home / "run.log").stat()
    except FileNotFoundError:
        return (0, 0)
    return (info.st_ino, info.st_size)


def card_timeout(home, position):
    inode, offset = position
    try:
        with (home / "run.log").open("rb") as stream:
            info = os.fstat(stream.fileno())
            if (inode and info.st_ino != inode) or info.st_size < offset:
                return None
            stream.seek(offset)
            lines = stream.read().decode("utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return None
    failure = None
    for line in reversed(lines):
        if "[kit] agent_kit " in line:
            return failure
        if (failure is None and "[market] join as shop failed: 400" in line
                and "cannot read an agent card at " in line and "(TimeoutError)" in line):
            failure = line.strip()
    return None


def launch(home, meta, version):
    """Start the selected version and monitor it without holding the caller's lock."""
    home, meta = Path(home), Path(meta)
    try:
        position = log_position(home)
    except OSError as error:
        print(f"Could not observe startup log for {version}: {error}", file=sys.stderr)
        position = None
    deadline = time.monotonic() + WATCH_SECONDS
    subprocess.run(
        ["tmux", "new", "-d", "-s", "r4v1", str(home / "run.sh")],
        cwd=home, capture_output=True, check=True,
    )
    try:
        token = uuid.uuid4().hex
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=meta, delete=False) as stream:
            stream.write(token)
            staged = Path(stream.name)
        staged.replace(meta / GENERATION_FILE)
        if position is None:
            return
        digest = config_digest(home)
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), str(home), str(meta), str(version),
             token, digest, str(deadline), str(position[0]), str(position[1])],
            cwd=home,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as error:
        print(f"Could not schedule shop startup monitoring for {version}: {error}", file=sys.stderr)


def shop_alive():
    return subprocess.run(
        ["tmux", "has-session", "-t", "r4v1"], capture_output=True, check=False,
    ).returncode == 0


def current_launch(home, meta, token, digest):
    return ((meta / GENERATION_FILE).read_text(encoding="utf-8") == token
            and config_digest(home) == digest)


def watch(home, meta, version, token, digest, deadline, position):
    attempts = 0
    while time.monotonic() < deadline and attempts < MAX_RETRIES:
        if not current_launch(home, meta, token, digest):
            return
        failure = None if shop_alive() else card_timeout(home, position)
        if failure:
            time.sleep(RETRY_DELAY_SECONDS)
            with deploy_lock(meta):
                # Do not repeat a launch that was superseded or recovered while waiting.
                if not current_launch(home, meta, token, digest) or shop_alive():
                    return
                failure = card_timeout(home, position)
                if not failure:
                    return
                position = log_position(home)
                deadline = time.monotonic() + WATCH_SECONDS
                attempts += 1
                try:
                    result = subprocess.run(
                        [str(home / "ensure.sh")], cwd=home,
                        capture_output=True, timeout=10, check=False,
                    )
                    record(meta, "card_timeout_retry", version, attempt=attempts,
                           failure=failure, ensure_exit=result.returncode)
                except (OSError, subprocess.TimeoutExpired) as error:
                    record(meta, "card_timeout_retry", version, attempt=attempts,
                           failure=failure, error=type(error).__name__)
            continue
        time.sleep(max(0, min(POLL_SECONDS, deadline - time.monotonic())))


if __name__ == "__main__":
    home, meta, version, token, digest, deadline, inode, offset = sys.argv[1:]
    try:
        watch(Path(home), Path(meta), version, token, digest, float(deadline),
              (int(inode), int(offset)))
    except OSError as error:
        record(Path(meta), "startup_monitor_error", version, error=type(error).__name__)
