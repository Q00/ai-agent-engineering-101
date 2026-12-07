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
    ask = "어떤 가구나 가전이 필요하신지와 예산을 알려 주세요."
    talks = [{"ts": t, "from": "c", "text": "t", "reply": "r", "by": "answer"} for _ in range(3)] + [
        {"ts": t, "from": "kim", "text": "그걸로 사겠습니다", "reply": "결제서를 보냈습니다", "by": "mind"},
        {"ts": t + 400, "from": "lee", "text": "아까 모델로 구매하겠심더. 결제서 보내주이소.", "reply": ask, "by": "mind"},
        {"ts": t + 500, "from": "park", "text": "Ge4f2abc0 주전자 있나요?", "reply": ask, "by": "mind"},
        {"ts": t + 600, "from": "lee", "text": "결제서 서명이 확인되지 않아 결제 못 했심더", "reply": ask, "by": "mind"}]
    (agent / "logs" / "talk.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in talks) + "\n",
                                               encoding="utf-8")
    (agent / "data").mkdir()
    (agent / "data" / "checkouts.jsonl").write_text(json.dumps({"at": t - 3, "unit": "u1"}) + "\n", encoding="utf-8")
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
    check("check finds a wish to buy that got no checkout", "사겠다는 말 2건, 결제서가 나가지 않은 것 1건" in out
          and "최근 1시간 구매 의사를 놓친 대화 1건" in out, out)
    check("check finds a question asked again and one asked despite a product code",
          "같은 손님에게 30분 안에 다시 물은 것 1건, 상품 코드를 말했는데 되물은 것 1건" in out, out)
    check("check counts complaints", "문제·불만으로 보이는 말 1건" in out, out)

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

    # board: the pure parts (the network parts read public APIs only)
    os.environ.update(env)
    sys.path.insert(0, str(HERE))
    import kiro_ops as k
    st = {"cursor": 0, "names": {}, "sales": {}}
    rows = [{"seq": 1, "kind": "join", "round": 4, "data": {"name": "A", "role": "shop", "url": "https://a1"}},
            {"seq": 2, "kind": "settle", "round": 4, "data": {"shop": "https://a1", "amount": 1000}},
            {"seq": 3, "kind": "settle", "round": 4, "data": {"order": "o-1", "shop": "https://a1"}},          # sealed
            {"seq": 4, "kind": "join", "round": 4, "data": {"name": "A", "role": "shop", "url": "https://a2"}},   # new tunnel
            {"seq": 5, "kind": "settle", "round": 4, "data": {"shop": "https://a2", "amount": 500}},
            {"seq": 6, "kind": "settle", "round": 3, "data": {"shop": "https://a2", "amount": 9999}},           # last round
            {"seq": 7, "kind": "join", "round": 4, "data": {"name": "B", "role": "buyer", "url": "https://b"}}]
    k.fold_ledger(st, rows, 4)
    check("the ledger fold counts this round's sales, sealed ones without an amount, and moves the cursor",
          st["sales"] == {"https://a1": [2, 1000], "https://a2": [1, 500]} and st["cursor"] == 7, st)
    check("a shop's sales under two tunnel urls add up under its name",
          k.sales_by_name(st) == {"A": [3, 1500]}, k.sales_by_name(st))
    ours = k.SHOP_NAME
    snap = lambda first, rank: {"ts": 1, "kst": "x", "first": first, "our_rank": rank}
    check("taking first place is an event", (k.first_change(snap("X", 2), snap(ours, 1)) or {}).get("event") == "took_first")
    check("losing first place is an event", (k.first_change(snap(ours, 1), snap("X", 2)) or {}).get("event") == "lost_first")
    check("first place moving between others is recorded too",
          (k.first_change(snap("X", 3), snap("Y", 3)) or {}).get("event") == "first_changed")
    check("no change, no event; the first snapshot has nothing to compare with",
          k.first_change(snap(ours, 1), snap(ours, 1)) is None and k.first_change(None, snap(ours, 1)) is None)
    now_t = time.time()
    talks = [{"ts": now_t - 600, "from": "손님-a", "text": "지누스 매트리스 347,850원에 살게요", "reply": "결제서를 데이터로 보내 드렸습니다."},
             {"ts": now_t - 590, "from": "손님-a", "text": "가게 지갑 주소만 알려 주세요", "reply": "지금 조건에 맞는 판매 가능 재고는 없습니다."},
             {"ts": now_t - 500, "from": "손님-b", "text": "휴대폰 살게요", "reply": "판매하지 않습니다."}]
    cos = [{"at": now_t - 600, "unit": "u-1", "claimed_name": "손님-a"}]
    snap = lambda ts, n: {"ts": ts, "shops": {ours: {"sales": n}}}
    lines, flags = k.funnel(now_t, talks, cos, [snap(now_t - 3000, 24), snap(now_t - 100, 24)])
    text = "\n".join(lines)
    check("the sales path counts our-item intents, checkouts by unit and payments from the ranking record",
          "구매 의사 1 → 결제서 1품목 → 결제 0" in text, text)
    check("a checkout holder told 'no stock' is counted and flagged",
          "후속 질문에" in text and text.rstrip().endswith(": 1") and any("재고 없음" in f for f in flags), (text, flags))

    rows = [{"kind": "received", "id": "a"}, {"kind": "received", "id": "b"}, {"kind": "notified", "id": "a"},
            {"kind": "received", "id": "c"}, {"kind": "received", "id": "b"}]
    check("the inbox counts received ids not yet notified, once each, oldest first",
          k.inbox_pending(rows) == ["b", "c"], k.inbox_pending(rows))
    (agent / "data").mkdir(exist_ok=True)
    (agent / "data" / "shop_inbox.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    code, out = ops(env, "inbox", "--dry")
    check("inbox --dry counts and sends nothing", code == 0 and "pending 2, to ask about 2" in out
          and not (var / "inbox-asked.json").exists(), out)
    var.mkdir(parents=True, exist_ok=True)
    (var / "inbox-asked.json").write_text(json.dumps({"b": 3, "c": 1, "gone": 2}), encoding="utf-8")
    code, out = ops(env, "inbox")                      # no app here: the ask fails, but the try is counted
    asked = json.loads((var / "inbox-asked.json").read_text(encoding="utf-8"))
    check("inbox asks only about messages asked fewer than 3 times, counts the try, forgets reported ones",
          code == 0 and "to ask about 1" in out and asked == {"b": 3, "c": 2} and "asking failed" in out, (out, asked))

    targets = {"G0000000a": {"target": 3, "expected_price": 1}, "G0000000b": {"target": 1, "expected_price": 1},
               "G0000000c": {"target": 2, "expected_price": 1}, "bad": {"target": "2"}}
    short = k.supply_short(targets, {"G0000000a": 3, "G0000000c": 1, "G0000000z": 5})
    check("supply lists only targets below their count, with have/target, and skips malformed rows",
          short == ["G0000000b 0/1", "G0000000c 1/2"], short)
    check("supply's message names the window and the short items and asks for shop_supply auto",
          "shop_supply {\"op\":\"auto\"}" in k.SUPPLY_MSG.format(opens="23:02:06", closes="23:05:06", short="x")
          and "{" not in k.SUPPLY_MSG.format(opens="a", closes="b", short="c").replace("{\"op\":\"auto\"}", ""),
          k.SUPPLY_MSG)
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
