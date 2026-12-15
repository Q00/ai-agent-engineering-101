"""Prepare a pinned Aquarium kit with a non-blocking A2A observation hook."""

import hashlib
from pathlib import Path
import sys

BASE = "c2eff53ae31197732350ccb87294825395f706bed305c1a0da73a9e4b1d5c0b5"
CLASS = "    class Agent(AgentExecutor):"
INGRESS = '            claim = meta.get("from") or (data.get("from") if isinstance(data, dict) else None)'


def build(raw):
    if hashlib.sha256(raw).hexdigest() != BASE:
        raise ValueError("shop kit changed")
    text = raw.decode()
    if text.count(CLASS) != 1 or text.count(INGRESS) != 1:
        raise ValueError("unexpected A2A entrypoint")
    nl = "\r\n" if "\r\n" in text else "\n"
    setup = """    nonfood_recorder = None
    try:
        from nonfood_observer import Recorder
        nonfood_recorder = Recorder(root.parent / "nonfood-private")
    except Exception:
        log("[nonfood] recorder unavailable")

"""
    hook = """
            if nonfood_recorder is not None:
                try:
                    nonfood_recorder.offer(getattr(context.message, "message_id", None), claim, text, data)
                except Exception:
                    pass  # Telemetry must never block customer handling.
"""
    text = text.replace(CLASS, setup.replace("\n", nl) + CLASS)
    text = text.replace(INGRESS, INGRESS + hook.replace("\n", nl))
    compile(text, "<nonfood-shop-candidate>", "exec")
    return text.encode()


if __name__ == "__main__":
    source, destination = map(Path, sys.argv[1:])
    with destination.open("xb") as f:
        f.write(build(source.read_bytes()))
