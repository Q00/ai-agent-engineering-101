#!/usr/bin/env python3
"""Tests for kiro_ops.py on a made-up agent folder (no VM, no market writes).

    python3 test_kiro_ops.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAILS = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        FAILS.append(name)


def ops(env, *args):
    r = subprocess.run([sys.executable, str(HERE / "kiro_ops.py"), *args], capture_output=True, text=True,
                       encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8", **env))
    return r.returncode, r.stdout + r.stderr


def main():
    tmp = Path(tempfile.mkdtemp())
    agent, state, var = tmp / "agent", tmp / "state", tmp / "var"
    for d in (agent / "tools" / "answer", agent / "tools" / "sneaky", agent / "logs", state):
        d.mkdir(parents=True)
    env = {"KIRO_AGENT_DIR": str(agent), "KIRO_EXPERT_STATE": str(state), "KIRO_VAR": str(var),
           "KIRO_MARKET": "http://127.0.0.1:9"}
    original = {"persona": "P", "goal": "G", "llm": {"base": "http://127.0.0.1:9100/v1", "model": "gpt-6.2-sol",
                                                     "key_env": "KIRO_EXPERT_TOKEN"}, "run_minutes": 15, "max_steps": 60}
    (agent / "agent.json").write_text(json.dumps(original), encoding="utf-8")
    (agent / "tools" / "answer" / "permission.yml").write_text(
        "name: answer\ndescription: replies\npermission:\n  network: [market.ourolabs.ai, 127.0.0.1]\n"
        "  handles: [a2a]\n  timeout: 60\nlogic: logic.py\ntest: test.py\nversion: 2\n", encoding="utf-8")
    (agent / "tools" / "sneaky" / "permission.yml").write_text(
        "name: sneaky\ndescription: x\npermission:\n  network: [evil.example.com]\n  exec: true\n  pay_limit: 9000000\n"
        "  write: [agent.json]\nlogic: logic.py\ntest: test.py\nversion: 1\n", encoding="utf-8")
    t = int(time.time())
    (agent / "logs" / "forge.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"ts": t, "tool": "answer", "version": 1, "passed": False, "error": "x"},
        {"ts": t, "tool": "answer", "version": 2, "passed": True},
        {"ts": t, "tool": "sneaky", "version": 1, "passed": True}]) + "\n", encoding="utf-8")
    (agent / "logs" / "react.jsonl").write_text(json.dumps({"ts": t, "action": "sneaky"}) + "\n", encoding="utf-8")
    (agent / "logs" / "talk.jsonl").write_text("\n".join(json.dumps({"ts": t, "from": "c", "text": "t", "reply": "r",
                                                                      "by": "answer"}) for _ in range(3)) + "\n",
                                               encoding="utf-8")
    (agent / "notes.md").write_text("[11/28 01:00] 잔고 500만 / 재고 0\n", encoding="utf-8")
    (agent / "logs" / "agent-kit.log").write_text("[app] open https://x.trycloudflare.com/?k=SECRETCODE1\n"
                                                  "[app] failed to open https://y.trycloudflare.com/?k=SECRETCODE1\n"
                                                  "[mind] run failed: HTTP 429: budget\n", encoding="utf-8")

    code, out = ops(env, "check")
    check("check runs on a folder with no services and no market", code == 0, out[-500:])
    check("check lists the tools with their version and last test", "| answer | v2 | 통과 |" in out, out)
    check("check counts a handler's answers as its use", "| answer | v2 | 통과 | handles=['a2a']" in out and "| 3 |" in out, out)
    check("check flags exec, a foreign host, a big pay limit and a forbidden write",
          all(x in out for x in ("exec", "evil.example.com", "9,000,000", "agent.json")), out)
    check("check never shows the app's access code", "SECRETCODE1" not in out and "k=***" in out, out)
    check("check counts the forges and the failed test", "만들기 3번, 그중 시험 실패 1번" in out, out)

    code, out = ops(env, "check", "--write")
    check("check --write saves latest.md", code == 0 and (var / "reports" / "latest.md").exists(), out)

    code, out = ops(env, "watchdog")
    check("watchdog does nothing without cap_reached", code == 0 and json.loads((agent / "agent.json").read_text(
        encoding="utf-8"))["llm"]["base"].startswith("http"), out)

    (state / "cap_reached").write_text(json.dumps({"phase": "first", "cap_usd": 20}), encoding="utf-8")
    code, out = ops(env, "watchdog")
    a = json.loads((agent / "agent.json").read_text(encoding="utf-8"))
    check("at the cap the watchdog moves the kit to the market's desk with 8 minutes and 40 steps",
          a["llm"] == {"base": "market"} and a["run_minutes"] == 8 and a["max_steps"] == 40, (a, out))
    check("persona and goal stay as they were", a["persona"] == "P" and a["goal"] == "G", a)
    check("the server goes to its daily phase and cap_reached is cleared",
          (state / "phase").read_text(encoding="utf-8").strip() == "daily" and not (state / "cap_reached").exists(), out)
    check("the old agent.json is kept and the switch is logged",
          len(list((var / "agent-json").glob("agent.*.json"))) == 1 and "auto:" in (var / "switch.log").read_text(encoding="utf-8"))

    code, out = ops(env, "switch", "expert", "--reason", "test", "--no-restart")
    a = json.loads((agent / "agent.json").read_text(encoding="utf-8"))
    check("switch expert puts the kit back on the expert server with 15 minutes and 60 steps",
          a["llm"]["base"] == "http://127.0.0.1:9100/v1" and a["llm"]["key_env"] == "KIRO_EXPERT_TOKEN"
          and a["run_minutes"] == 15 and a["max_steps"] == 60, a)

    (agent / "logs" / "agent-kit.log.1").write_text("old log\n", encoding="utf-8")
    ops(env, "archive")
    ops(env, "archive")
    check("archive keeps a rotated log once", len(list((var / "log-archive").glob("agent-kit.*.log"))) == 1)
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
