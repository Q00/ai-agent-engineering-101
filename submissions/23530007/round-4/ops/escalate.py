#!/usr/bin/env python3
"""Which model the shop agent thinks with, decided by events, not by money.

    python ops/escalate.py status                 the current level, why, and until when
    python ops/escalate.py up "<reason>" [--minutes 30]   call the heavy model now (ops/tell.py does this too)
    python ops/escalate.py down                   back to the routine model now

Routine work (pulse, restock, forum, sleep) runs on ROUTINE (Sonnet 5.5). The heavy model (Opus 5.5) is called when
something needs judgement or engineering, and stays for HOLD minutes after the last such event:
  - our shop answered a test question badly (watch.py probe)
  - a tool failed its test or failed when called (logs/forge.jsonl, tools/index.json)
  - a customer complaint or a payment problem reached the agent (the handler deferred it)
  - an instruction from the owner, the analyst, the strategist or the watcher (ops/tell.py, brain.py, watch.py)
  - the wallet does not match the ledger, sales stalled, the strategist woke on an event
watch.py calls check() every minute; the others call up(). The proxy (ops/llm_proxy.py) re-reads ops/llm.json when it
changes, so the next model call already uses the new model. Every change is logged in logs/model.jsonl. The money caps
in llm.json stay only as a guard against a runaway loop; they do not choose the model.
"""
import argparse
import json
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
R4 = OPS.parent
LLM = OPS / "llm.json"
ROUTINE = "claude-sonnet-5-5"
HEAVY = "claude-opus-5-5"
FALLBACK = {HEAVY: ROUTINE, ROUTINE: "claude-haiku-5-5"}
HOLD = 30                                            # minutes the heavy model stays after the last event


def state_path():
    sys.path.insert(0, str(OPS))
    import status as S
    return S.config()["state_dir"] / "escalation.json"


def read(path=None):
    try:
        return json.loads((path or state_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"level": "routine", "until": 0, "reasons": []}


def write(st, path=None):
    p = path or state_path()
    tmp = p.with_name("." + p.name + ".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def set_model(model, reason):
    """Point the proxy's "agent" client at model (atomic write; the proxy picks it up on its next call)."""
    cfg = json.loads(LLM.read_text(encoding="utf-8"))
    a = cfg["clients"]["agent"]
    if a.get("model") == model:
        return False
    old = a.get("model")
    a["model"] = model
    a["refusal_fallback"] = FALLBACK.get(model, ROUTINE)
    tmp = LLM.with_name(".llm.json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(LLM)
    with open(R4 / "logs" / "model.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": int(time.time()), "from": old, "to": model, "why": reason[:300]}, ensure_ascii=False) + "\n")
    return True


def up(reason, minutes=HOLD, path=None):
    """An event that needs the heavy model: switch now (or keep it) and hold it for `minutes` from now."""
    st = read(path)
    now = time.time()
    st["until"] = max(st.get("until", 0), now + minutes * 60)
    st["reasons"] = ([{"ts": int(now), "why": reason[:200]}] + list(st.get("reasons") or []))[:12]
    if st.get("level") != "heavy":
        st["level"], st["since"] = "heavy", int(now)
    write(st, path)
    set_model(HEAVY, reason)
    return st


def down(reason="no event for a while", path=None):
    st = read(path)
    st.update(level="routine", until=0, since=int(time.time()))
    write(st, path)
    set_model(ROUTINE, reason)
    return st


def check(path=None):
    """Called every minute by watch.py after it has gathered this round's events through up(): back to the routine
    model once the hold has run out."""
    st = read(path)
    if st.get("level") == "heavy" and time.time() >= st.get("until", 0):
        return down(path=path)
    if st.get("level") != "heavy":                   # keep llm.json in line with the state (a hand edit, a restart)
        set_model(ROUTINE, "routine level")
    return st


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["status", "up", "down"])
    ap.add_argument("reason", nargs="?", default="by hand")
    ap.add_argument("--minutes", type=float, default=HOLD)
    a = ap.parse_args()
    if a.cmd == "up":
        st = up(a.reason, a.minutes)
    elif a.cmd == "down":
        st = down(a.reason)
    else:
        st = read()
    left = max(0, int((st.get("until", 0) - time.time()) / 60))
    model = json.loads(LLM.read_text(encoding="utf-8"))["clients"]["agent"]["model"]
    print(f"level {st.get('level')} · model {model}" + (f" · {left}분 더" if st.get("level") == "heavy" else ""))
    for r in (st.get("reasons") or [])[:5]:
        print(f"  {time.strftime('%m-%d %H:%M', time.localtime(r['ts']))} {r['why']}")


if __name__ == "__main__":
    main()
