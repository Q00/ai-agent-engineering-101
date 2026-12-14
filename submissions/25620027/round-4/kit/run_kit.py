# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Isolate the official kit's authenticated app link from all ordinary logs."""

from __future__ import annotations

import os
import re
import secrets
import select
import signal
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

MARKET = "https://market.ourolabs.ai"
OPEN_AT = datetime.fromisoformat("2026-11-24T19:00:00+09:00").timestamp()
BASE = Path("/docker/ax-r4-25620027")
KIT_USER = 10001
KIT = "/opt/r4/kit_entry.py"
RELAY = "/opt/r4/llm_relay.py"
LLM_PRIVATE = Path("/run/r4-llm")
USAGE_PUBLIC = Path("/run/r4-usage")
ACTIVITY_DIR = Path("/tmp/r4-activity")
LLM_BASE = "http://127.0.0.1:8788/v1"
RUNTIME = Path("/round-4")
CONFIG = Path("/run/r4-agent.env")
STDOUT = Path("/run/r4-stdout")
LINK_NAME = "app-link.private"
STDERR_NAME = "kit-stderr.log"
STDERR_MAX = 256 * 1024
STDERR_LINE_MAX = 8 * 1024
LINK_QUERY = re.compile(r"([?&]k=)[^\s&]+", re.IGNORECASE)
AGENT_NAME = "SUNGJINHO"
TUNNEL_ORIGIN = r"https://[a-z0-9-]+\.trycloudflare\.com"
APP_URL = re.compile(rf"{TUNNEL_ORIGIN}/\?k=[A-Za-z0-9_-]+")
APP_LINE = re.compile(r"\[app\] open (\S+)")


def private_path(path, mode, *, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if (
        not expected(info.st_mode)
        or info.st_uid != 0
        or stat.S_IMODE(info.st_mode) != mode
    ):
        raise ValueError("invalid private file permissions")


def atomic_text(path, value):
    # The temporary and final files are both 0600 inside an owner-only directory.
    with NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", delete=False
    ) as f:
        temporary = Path(f.name)
        try:
            f.write(value)
            f.flush()
            os.fsync(f.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def read_config(path):
    private_path(path, 0o600)
    required = ("MARKET_OWNER", "R4_AGENT_NAME")
    values = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        key, sep, value = raw.partition("=")
        if not sep or key not in (*required, "R4_CLOSE_AT") or key in values:
            raise ValueError("invalid private env entry")
        value = value.strip()
        if not value or any(not 33 <= ord(char) <= 126 for char in value):
            raise ValueError("invalid private env value")
        values[key] = value
    if not all(key in values for key in required):
        raise ValueError("missing private env entry")
    if values["R4_AGENT_NAME"] != AGENT_NAME:
        raise ValueError("invalid agent name")
    if "R4_CLOSE_AT" in values:
        close_at(values["R4_CLOSE_AT"])
    return values


def close_at(value):
    if value.isascii() and value.isdecimal() and 0 < int(value) < 10**10:
        return int(value)
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("R4_CLOSE_AT requires a timezone")
    return int(parsed.timestamp())


def capture_link(line, target):
    matched = APP_LINE.fullmatch(line.rstrip("\r\n"))
    if not matched or not APP_URL.fullmatch(matched[1]):
        return
    if not target.is_file() or target.read_text(encoding="utf-8").strip() != matched[1]:
        atomic_text(target, matched[1] + "\n")


def append_stderr(target, line, secrets):
    safe = LINK_QUERY.sub(r"\1[redacted]", line)
    for value in secrets:
        safe = safe.replace(value, "[redacted]")
    data = safe.encode("utf-8")[: STDERR_LINE_MAX - 1].rstrip(b"\r\n") + b"\n"
    if target.exists():
        private_path(target, 0o600)
        if target.stat().st_size + len(data) > STDERR_MAX:
            target.replace(target.with_suffix(".log.1"))
    descriptor = os.open(
        target, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600
    )
    with os.fdopen(descriptor, "ab") as log:
        log.write(data)


def drain_stderr(stream, target, secrets):
    for line in stream:
        try:
            append_stderr(target, line, secrets)
        except (OSError, ValueError):
            # Keep draining the pipe even if the private sink is unavailable.
            continue


def run_kit():
    if time.time() < OPEN_AT:
        return 2
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from llm_relay import read_model

    values = read_config(CONFIG)
    private_path(STDOUT, 0o700, directory=True)
    private_path(LLM_PRIVATE, 0o700, directory=True)
    config = LLM_PRIVATE / "model.env"
    private_path(config, 0o600)
    _, model = read_model(config)
    auth = secrets.token_urlsafe(24)
    ACTIVITY_DIR.mkdir(mode=0o700, exist_ok=True)
    os.chown(ACTIVITY_DIR, KIT_USER, KIT_USER)
    (USAGE_PUBLIC / "drain").unlink(missing_ok=True)
    child_env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "TZ": "UTC",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    relay = subprocess.Popen(
        [
            sys.executable,
            "-IBu",
            RELAY,
            "--model-config",
            str(config),
            "--private",
            str(LLM_PRIVATE),
            "--projection",
            str(USAGE_PUBLIC / "today.json"),
            "--budget-policy",
            "/opt/r4/budget-policy.json",
        ],
        env=child_env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        start_new_session=True,
    )
    try:
        relay.stdin.write(auth + "\n")
        relay.stdin.close()
        readable, _, _ = select.select([relay.stdout], [], [], 15)
        if not readable or relay.stdout.readline().strip() != "8788":
            return 2
        return run_agent(values, model, auth, child_env, relay)
    finally:
        if relay.poll() is None:
            relay.terminate()
            try:
                relay.wait(12)
            except subprocess.TimeoutExpired:
                relay.kill()
                relay.wait()
        relay.stdout.close()


def run_agent(values, model, auth, child_env, relay):
    link = STDOUT / LINK_NAME
    link.unlink(missing_ok=True)
    name = values.pop("R4_AGENT_NAME")
    values.pop("R4_CLOSE_AT", None)  # published as round-override.json for forged tools
    redact = (values["MARKET_OWNER"], auth)
    values.update(
        child_env,
        HOME="/home/r4kit",
        AGENT_LLM_BASE=LLM_BASE,
        AGENT_LLM_MODEL=model,
        AGENT_LLM_KEY=auth,
    )
    with subprocess.Popen(
        [
            sys.executable,
            "-IB",
            KIT,
            "run",
            "--dir",
            str(RUNTIME),
            "--market",
            MARKET,
            "--name",
            name,
            "--shop-only",
            "--tunnel",
            "--app",
            "8800",
            "--app-tunnel",
        ],
        env=values,
        user=KIT_USER,
        group=KIT_USER,
        extra_groups=[],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    ) as child:

        def stop(_signum, _frame):
            try:
                # SIGINT is the official kit's graceful tunnel cleanup path.
                os.kill(child.pid, signal.SIGINT)
            except ProcessLookupError:
                pass

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        stderr = threading.Thread(
            target=drain_stderr,
            args=(child.stderr, STDOUT / STDERR_NAME, redact),
            daemon=True,
        )
        stderr.start()

        def monitor_relay():
            relay.wait()
            if child.poll() is None:
                stop(None, None)

        threading.Thread(target=monitor_relay, daemon=True).start()
        for line in child.stdout:
            capture_link(line, link)
        result = child.wait()
        stderr.join()
        return 2 if relay.poll() is not None else result


if __name__ == "__main__":
    if sys.argv[1:] == ["--check-open"]:
        raise SystemExit(0 if time.time() >= OPEN_AT else 2)
    try:
        raise SystemExit(run_kit())
    except (OSError, ValueError):
        # No exceptions quoting credentials, request URLs or the private link.
        raise SystemExit(2) from None
