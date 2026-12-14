"""Shared lightweight inter-agent message bus (app-data/agent_bus.jsonl).

Used by Supervisor, CFO, Analyst, and Strategist to coordinate decisions and expose
their collaboration live in the Mini App Dashboard.
"""
import json
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUS_FILE = HERE / "app-data" / "agent_bus.jsonl"
MAX_KEEP = 100


def post_bus(sender: str, to: str, kind: str, msg: str, data: dict | None = None):
    BUS_FILE.parent.mkdir(exist_ok=True)
    row = {
        "ts": int(time.time()),
        "iso": datetime.now().astimezone().isoformat(timespec="seconds"),
        "from": sender,
        "to": to,
        "kind": kind,
        "msg": str(msg)[:300],
    }
    if data:
        row["data"] = data
    try:
        with open(BUS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        lines = BUS_FILE.read_text(encoding="utf-8").splitlines()
        if len(lines) > MAX_KEEP * 2:
            BUS_FILE.write_text("\n".join(lines[-MAX_KEEP:]) + "\n", encoding="utf-8")
    except OSError:
        pass


def read_bus(limit: int = 15) -> list[dict]:
    try:
        lines = BUS_FILE.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out
