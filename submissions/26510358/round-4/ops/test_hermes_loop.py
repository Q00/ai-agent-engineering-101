"""python ops/test_hermes_loop.py : Hermes-style guardrails and task list on a temp root."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import hermes_loop as h  # noqa: E402

T = 1_796_120_000.0
root = Path(tempfile.mkdtemp(prefix="hermes-loop-"))
(root / "logs").mkdir()
(root / "ops").mkdir()


def obs(ok=True, err=None, status=None):
    r = {"ok": True, "result": {"ok": ok} if ok else {"ok": False, "error": err, **({"status": status} if status else {})}}
    return json.dumps(r)


# classify: tool failure, throttle, kit error, success
assert h.classify(obs(False, "restock_verdict")) == (True, "restock_verdict", False)
assert h.classify(obs(False, "quote_unavailable", 429))[2] is True
assert h.classify("error: no tool 'x'")[0] is True
assert h.classify(obs())[0] is False

# counts: failures since the tool's last passing forge; volatile args ignored; 429 is not a replay
buy = {"mode": "buy", "sku": "G1", "qty": 2}
steps = [{"ts": T - 9000, "action": "pay_guard", "args": dict(buy, price_caps={"A": 1}), "observation": obs(False, "restock_verdict")}]
steps += [{"ts": T - 3000 + i, "action": "pay_guard", "args": dict(buy, price_caps={"A": i}), "observation": obs(False, "restock_verdict")}
          for i in range(5)]
steps += [{"ts": T - 100, "action": "pay_guard", "args": buy, "observation": obs(False, "quote_unavailable", 429)}]
forges = [{"ts": T - 5000, "tool": "pay_guard", "passed": True}]          # resets the one at T-9000
exact, same, churn, reset = h.counts(steps, forges, T)
sig = h.signature("pay_guard", buy)
assert exact[sig] == 5 and same[("pay_guard", "restock_verdict")] == 5, (exact, same)

# before_call: 5 identical failures -> block; other args allowed
assert "Blocked pay_guard" in h.check_move({"action": "pay_guard", "args": dict(buy, price_caps={"A": 9})}, exact, same, churn, {})
assert h.check_move({"action": "pay_guard", "args": dict(buy, sku="G2")}, exact, same, churn, {}) is None
assert h.check_move({"action": "sleep", "args": {}}, exact, same, churn, {}) is None

# forge churn: 6 forges in 3 h -> block, unless it is the [>] task's tool; warning skips the [>] tool too
fg = [{"ts": T - 60 * i, "tool": "card_writer", "passed": True} for i in range(6)]
_, _, churn, _ = h.counts([], fg, T)
mv = {"action": "forge_tool", "args": {"name": "card_writer"}}
assert "Blocked forge_tool card_writer" in h.check_move(mv, {}, {}, churn, {})
assert h.check_move(mv, {}, {}, churn, {}, top_task="card_writer를 다시 forge") is None
assert any("forge_churn" in w for w in h.warnings({}, {}, churn, {}))
assert not h.warnings({}, {}, churn, {}, top_task="card_writer")
assert any("same_tool_failure" in w for w in h.warnings(exact, same, {}, reset))

# task list: rank by the tool asked for, owner mark first, one in_progress, resolved and vanished items complete
P = ["카드 첫 줄 고칠 것. card_writer를 다시 forge",
     "재입고: pay_guard를 다시 forge할 것",
     "[주인 최우선 12-01] warranty_refund 먼저",
     "결제서 2장: a2a_handler 마지막 forge 이후 0건, 24시간 17건"]
st = {}
op = h.update_tasks(P, st, T)
assert [st[i]["label"] for i in op] == ["owner", "money", "card"], [st[i]["label"] for i in op]
assert [st[i]["status"] for i in op] == ["in_progress", "pending", "pending"]
assert st[h.task_id(P[3])]["status"] == "completed"                       # the harness says it holds
op = h.update_tasks(P[:2], st, T + 60)                                    # owner item left the harness
assert st[h.task_id(P[2])]["status"] == "completed" and st[op[0]]["label"] == "money"
assert st[h.task_id(P[1].replace("forge", "forge"))]["status"] == "in_progress"
assert h.task_id("문제 12건 (3:20)") == h.task_id("문제 7건 (9:05)")         # counts and times do not split an item
txt = h.format_tasks(st, op, T + 60)
assert txt.startswith(h.HEADER) and "[>]" in txt and "Memory rule" in txt

# owner overrides beat the "주인 최우선" mark and the tool rank
st2 = {}
op2 = h.update_tasks(P, st2, T, overrides=[{"match": "재입고", "rank": -1, "label": "owner: restock"}])
assert st2[op2[0]]["label"] == "owner: restock" and st2[op2[1]]["label"] == "owner", [st2[i]["label"] for i in op2]

# prepare: first step gets the list once; later steps get only in-run warnings
(root / "harness_check.json").write_text(json.dumps({"problems": P}), encoding="utf-8")
body = {"messages": [{"role": "system", "content": "S"}, {"role": "user", "content": "CTX"}]}
b1 = h.prepare(body, root, T)
assert h.HEADER in b1["messages"][1]["content"] and len(b1["messages"]) == 2
assert json.loads((root / "ops" / "task_list.json").read_text())["items"]
step = json.dumps({"thought": "t", "action": "recall", "args": {"q": "x"}})
same_obs = "Observation: " + obs()
later = {"messages": body["messages"] + [{"role": "assistant", "content": step}, {"role": "user", "content": same_obs}] * 2}
b2 = h.prepare(later, root, T)
assert b2["messages"][1]["content"] == "CTX" and "idempotent_no_progress" in b2["messages"][-1]["content"]


# 12-01 23:50 memory rule enforced at write time: a negative claim with no next step is blocked, with one it passes
neg = {"mode": "patch", "section": "FAILED", "prefix": "12-01 20:57",
       "line": "12-01 20:57 warranty_refund v10 시험 통과; 고객 자동통지 미구현, 보증 비활성 유지."}
assert h.check_move({"action": "memory", "args": neg}, {}, {}, {}, {}).startswith("Blocked memory")
fixed = dict(neg, line="12-01 20:57 blocker=stock_and_price warranty_hours 24 미반영 다음: stock_and_price forge")
assert h.check_move({"action": "memory", "args": fixed}, {}, {}, {}, {}) is None
assert h.check_move({"action": "memory", "args": {"mode": "patch", "section": "NOW", "line": "FUNNEL m=1"}}, {}, {}, {}, {}) is None
# stale FAILED lines come back as a memory review; clean notes give none
(root / "notes.md").write_text("RULES\nr\n\nNOW\nFUNNEL x 미구현\n\nFAILED\n" + neg["line"] + "\n" + fixed["line"] + "\n", encoding="utf-8")
assert h.stale_failed(root) == [neg["line"]]          # NOW lines are not FAILED; the line with a next step is fine
assert "Memory review" in h.memory_review(root)
(root / "notes.md").write_text("RULES\nr\n\nNOW\nn\n\nFAILED\n" + fixed["line"] + "\n", encoding="utf-8")
assert h.memory_review(root) is None
# reread across runs: read_tool of one tool 8 times since its last forge is blocked; a forge restarts the count
rd = [{"ts": T - 5000 + i, "action": "read_tool", "args": {"name": "warranty_refund"}, "observation": "{}"} for i in range(8)]
rr = h.rereads(rd, [])
mv = {"action": "read_tool", "args": {"name": "warranty_refund"}}
assert h.check_move(mv, {}, {}, {}, {}, "", rr).startswith("Blocked read_tool") and h.reread_warnings(rr)
assert h.rereads(rd, [{"tool": "warranty_refund", "passed": True, "ts": T}]) == {}

# reprompt: the blocked move and a synthetic observation that says it did not run
rp = h.reprompt(body, step, "Blocked recall")
assert rp["messages"][-2]["role"] == "assistant" and '"executed": false' in rp["messages"][-1]["content"]
print("ok")

# After the required status, give a measured buyer-blocking failure a bounded repair turn.
with tempfile.TemporaryDirectory() as d:
    from unittest.mock import patch
    import time

    root = Path(d)
    (root / "ops").mkdir()
    (root / "logs").mkdir()
    task = "[S1 a2a_handler] B-19 선택된 결제서로 살 수 없음"
    h.save_state(root, {"items": {"i": {"text": task, "status": "in_progress"}}})
    scenario = {"id": "B-19", "tool": "a2a_handler", "kind": "conversation", "sev": 1, "status": "fail",
                "metrics": {"payable_selected_units": 0}, "detail": "선택한 계란 대신 결제서 두 장"}
    def measured(row=scenario, ts=T):
        (root / "ops/scenario_check.json").write_text(json.dumps(
            {"at": time.strftime("%F %H:%M", time.localtime(ts)), "results": [row]}))

    def clock(open_now=False, next_open=T+1000, ts=T):
        (root / "ops/market_clock.json").write_text(json.dumps(
            {"open_now": open_now, "at": ts, "next_open_ts": next_open}))

    def after_status(open_now=False, extra="", context="normal", ok=True):
        result = {"result": {"ok": ok, "supply": {"open": open_now}, "problems": [task]}}
        return {"messages": [{"role": "system", "content": "world"}, {"role": "user", "content": context},
                             {"role": "assistant", "content": '{"action":"status","args":{}}'},
                             {"role": "user", "content": "Observation: " + json.dumps(result) + extra}]}

    measured()
    clock()
    with patch.object(h, "now", return_value=T):
        routine = after_status()
        clock(True)
        assert h.prepare(routine, root, T) == routine
        clock(next_open=T+120)
        assert h.prepare(routine, root, T) == routine
        clock()
        for b in (after_status(True), after_status(ok=False),
                  after_status(context="Messages waiting for you (answer with reply):\n[]"),
                  after_status(extra="\n\nNew messages waiting for you (answer with reply):\n[]"),
                  after_status(context="This run is almost over: reply and sleep.")):
            assert h.prepare(b, root, T) == b
        measured(dict(scenario, status="pass"))
        assert h.prepare(routine, root, T) == routine
        measured(ts=T-1800)
        assert h.prepare(routine, root, T) == routine
        measured()
        h.log(root, {"kind": "forge_edit_rejected", "name": "a2a_handler", "file": "logic.py", "edit": 5, "count": 0})
        b = h.prepare(routine, root, T)
        note = b["messages"][-1]["content"]
        assert h.REPAIR_NOTE in note and "old 일치 0곳" in note
        for act, args in (("card_writer", {}), ("pay_guard", {"mode": "buy"}), ("sleep", {"seconds": 120})):
            assert "B-19" in h.guard(b, {"action": act, "args": args}, root, T)
        for act, args in (("reply", {}), ("a2a_handler", {}), ("warranty_refund", {"mode": "refund"}),
                          ("pay_guard", {"mode": "confirm"}), ("forge_tool", {"name": "a2a_handler"})):
            assert h.guard(b, {"action": act, "args": args}, root, T) is None
        clock(True)
        assert h.guard(b, {"action": "card_writer", "args": {}}, root, T) is None
        clock()
        h.log(root, {"kind": "buyer_candidate_rejected", "name": "a2a_handler", "scenario": "B-19", "why": "stale unit"})
        assert h.prepare(routine, root, T) == routine
        # After cooldown, two unsuccessful opportunities leave the following status free even if the model never forged.
        later = T + h.REPAIR_INTERVAL + 10
        clock(next_open=later+1000, ts=later)
        measured(ts=later)
        assert h.REPAIR_NOTE in h.prepare(routine, root, later)["messages"][-1]["content"]
        assert h.REPAIR_NOTE in h.prepare(routine, root, later+1)["messages"][-1]["content"]
        assert h.prepare(routine, root, later+2) == routine
print("ok checkout repair scheduling")
