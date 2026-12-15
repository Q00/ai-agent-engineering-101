"""Offline tests for the Claude team gateway: a fake model stands in for the CLI."""
import json
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

import os
os.environ["R4_ACCEPTANCE"] = "0"     # the fake tools of these tests are not real handlers; one test turns it on

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "gateway"))
os.environ["R4_PRICE_AT_START"] = "0"
import claude_cli  # noqa: E402
import compact  # noqa: E402
import roles as R  # noqa: E402
import router  # noqa: E402
import server  # noqa: E402
import team as T  # noqa: E402

KIT_SYSTEM = "You are an autonomous agent ... Fixed moves: forge_tool, read_tool, reply, write_note, sleep."
CONTEXT = "You are tester. Your goal: credits.\n\nYour tools:\n(none yet: forge the tools you need)"
AGENT = {"persona": "p", "goal": "g"}


def mv(action, thought="t", **args):
    return json.dumps({"thought": thought, "action": action, "args": args})


class FakeModel:
    """Answers by role, read from the system prompt; records every call."""

    def __init__(self, script):
        self.script, self.calls = script, []

    def __call__(self, model, system, prompt, timeout=90, effort=None, **kw):
        self.kw = getattr(self, 'kw', []) + [kw]
        if "You are the overseer" in system[:100]:
            role = "overseer"
        elif "You are the curator" in system[:100]:
            role = "curator"
        elif "toolsmith" in system[:200]:
            role = "toolsmith"
        elif "market analyst" in system[:200]:
            role = "analyst"
        elif "keep the team's strategy" in system:
            role = "strategist"
        elif "A teammate" in system[:400]:
            role = "consult"
        else:
            role = "seller" if "You are the seller" in system else "buyer"
        self.calls.append((role, model, prompt))
        self.systems = getattr(self, "systems", []) + [system]
        out = self.script[role]
        out = out.pop(0) if isinstance(out, list) else out
        if isinstance(out, Exception):
            raise out
        return {"text": out, "ms": 1, "cost_usd": 0.01, "usage": {"input_tokens": 5}}


def team(tmp_path, script, day_usd=100.0):
    fake = FakeModel(script)
    budget = T.Budget(tmp_path / "usage.json", day_usd=day_usd, opus_share=0.5)
    return T.Team(tmp_path / "agent", tmp_path / "state", call=fake, budget=budget), fake


def kit_messages(*steps, waiting=False):
    ctx = CONTEXT + ("\n\nMessages waiting for you (answer with reply):\n[{\"id\": \"m1\"}]" if waiting else "")
    msgs = [{"role": "system", "content": KIT_SYSTEM}, {"role": "user", "content": ctx}]
    for a, o in steps:
        msgs += [{"role": "assistant", "content": a}, {"role": "user", "content": "Observation: " + o}]
    return msgs


BRIEF = json.dumps({"focus": "buyer", "summary": "s", "priorities": ["x"], "pricing": "p", "buying": "b",
                    "tools_to_build": [], "avoid": []})


def test_first_run_writes_a_brief_then_the_brief_focus_picks_the_executor(tmp_path):
    tm, fake = team(tmp_path, {"strategist": BRIEF, "buyer": mv("sleep", seconds=60)})
    content, role = tm.complete(kit_messages(), AGENT)
    assert role == "buyer" and json.loads(content)["action"] == "sleep"
    assert [c[0] for c in fake.calls] == ["strategist", "buyer"]
    assert fake.calls[0][1] == claude_cli.OPUS and fake.calls[1][1] == claude_cli.SONNET
    assert tm.read_state()["brief"]["focus"] == "buyer"
    log = [json.loads(x) for x in (tmp_path / "agent/logs/subagents.jsonl").read_text().splitlines()]
    assert {e["role"] for e in log} == {"strategist", "buyer"}


def test_a_waiting_message_goes_to_the_seller_without_waiting_for_a_brief(tmp_path):
    tm, fake = team(tmp_path, {"seller": mv("reply", to="m1", text="네"), "strategist": BRIEF})
    content, role = tm.complete(kit_messages(waiting=True), AGENT)
    assert role == "seller" and json.loads(content)["action"] == "reply"
    assert "seller" in [c[0] for c in fake.calls]           # the brief may be written meanwhile, in the background


def test_the_last_move_routes_buying_work_to_the_buyer():
    msgs = kit_messages((mv("wholesale_buy", sku="a"), "{\"ok\": true}"))
    assert router.pick_executor(msgs, {"focus": "seller"}) == "buyer"
    msgs = kit_messages((mv("forge_tool", name="shop_handler"), "passed"))
    assert router.pick_executor(msgs, {"focus": "buyer"}) == "seller"


def test_consult_asks_opus_and_feeds_the_answer_back(tmp_path):
    tm, fake = team(tmp_path, {
        "strategist": BRIEF,
        "buyer": [mv("consult", who="strategist", question="stock milk?"), mv("sleep", seconds=60)],
        "consult": json.dumps({"answer": "yes, 3 units", "brief_update": {"buying": "milk x3"}})})
    tm.write_state(brief=json.loads(BRIEF), brief_at=int(tm.clock()))
    content, role = tm.complete(kit_messages(), AGENT)
    assert json.loads(content)["action"] == "sleep"
    assert [c[0] for c in fake.calls] == ["buyer", "consult", "buyer"]
    assert "yes, 3 units" in fake.calls[2][2]
    assert tm.brief()["buying"] == "milk x3"


def test_forge_goes_to_the_toolsmith(tmp_path):
    tool = {"name": "x", "description": "d", "permission": {"network": ["market.ourolabs.ai"]},
            "logic": "def run(args, kit):\n    return 1\n", "test": "def test(run, kit):\n    assert run({}, kit) == 1\n"}
    tm, fake = team(tmp_path, {"seller": mv("forge_tool", name="catalog", spec="read the catalog"),
                               "toolsmith": "here:\n" + json.dumps(tool)})
    tm.write_state(brief=R.DEFAULT_BRIEF, brief_at=int(tm.clock()))
    out = json.loads(tm.complete(kit_messages(), AGENT)[0])
    assert out["action"] == "forge_tool" and out["args"]["name"] == "catalog"
    assert "def run" in out["args"]["logic"] and "toolsmith" in out["thought"]
    assert "Reference, the kit's instructions" in fake.systems[1]     # in the cached system prompt


def test_a_refused_opus_call_falls_back_to_haiku(tmp_path):
    tm, fake = team(tmp_path, {"strategist": [claude_cli.Refused("safeguards"), BRIEF],
                               "buyer": mv("sleep", seconds=60)})
    tm.complete(kit_messages(), AGENT)
    assert [(c[0], c[1]) for c in fake.calls[:2]] == [("strategist", claude_cli.OPUS), ("strategist", claude_cli.HAIKU)]
    assert tm.read_state()["brief"]["focus"] == "buyer"


def test_market_tool_results_go_to_the_journal(tmp_path):
    tm, _ = team(tmp_path, {"seller": mv("sleep", seconds=60)})
    tm.write_state(brief=R.DEFAULT_BRIEF, brief_at=int(tm.clock()))
    tm.complete(kit_messages((mv("read_catalog"), "{\"items\": [1]}"), (mv("write_note", text="x"), "saved")), AGENT)
    tm.complete(kit_messages((mv("read_catalog"), "{\"items\": [1]}")), AGENT)
    j = tm.journal()
    assert len(j) == 1 and j[0]["tool"] == "read_catalog"


def test_server_keeps_the_socket_alive_and_answers_like_openai(tmp_path, monkeypatch):
    class Slow:
        def read_state(self):
            return {}

        def complete(self, messages, agent):
            import time
            time.sleep(3)                    # longer than the client's socket timeout
            return mv("sleep", seconds=60), "seller"
    monkeypatch.setattr(server, "KEEPALIVE", 0.5)
    (tmp_path / "agent.json").write_text(json.dumps(AGENT))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(Slow(), tmp_path / "agent.json", "k"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/v1/chat/completions"
    body = json.dumps({"model": "claude-team", "messages": kit_messages()}).encode()
    bad = urllib.request.Request(url, data=body, headers={"authorization": "Bearer nope"})
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(bad, timeout=5)
    req = urllib.request.Request(url, data=body, headers={"authorization": "Bearer k"})
    with urllib.request.urlopen(req, timeout=2) as r:   # 2 s socket timeout < 3 s answer: keep-alive must work
        out = json.load(r)
    assert json.loads(out["choices"][0]["message"]["content"])["action"] == "sleep"
    srv.shutdown()


def test_an_executor_session_gets_only_what_is_new(tmp_path):
    tm, fake = team(tmp_path, {"seller": [mv("read_cards"), mv("sleep", seconds=600)]})
    tm.write_state(brief=R.DEFAULT_BRIEF, brief_at=int(tm.clock()))
    m1 = kit_messages()
    a1, _ = tm.complete(m1, AGENT)
    m2 = m1 + [{"role": "assistant", "content": a1}, {"role": "user", "content": "Observation: CARD-TEXT"}]
    tm.complete(m2, AGENT)
    first, second = fake.calls[0][2], fake.calls[1][2]
    assert "The situation" in first and "The situation" not in second
    assert "CARD-TEXT" in second and a1 not in second       # its own move is already in the session
    assert "session_id" in fake.kw[0] and fake.kw[1]["resume"] == fake.kw[0]["session_id"]


def test_a_teammates_move_reaches_the_other_session(tmp_path):
    tm, fake = team(tmp_path, {"seller": [mv("read_cards"), mv("sleep", seconds=600)],
                               "buyer": mv("wholesale_buy", sku="a")})
    tm.write_state(brief=R.DEFAULT_BRIEF, brief_at=int(tm.clock()))
    m = kit_messages()
    a1, _ = tm.complete(m, AGENT)                                         # seller
    m += [{"role": "assistant", "content": a1}, {"role": "user", "content": "Observation: o1"}]
    m += [{"role": "assistant", "content": mv("wholesale_buy", sku="a")}, {"role": "user", "content": "Observation: o2"}]
    tm.complete(m + [{"role": "user", "content": "Messages waiting for you"}], AGENT)   # seller again
    # a waiting customer is answered on Opus, in that model's own session: it gets the whole run, the teammate's
    # move and both observations included
    assert fake.calls[-1][1] == claude_cli.SONNET          # the first move for a waiting customer: the seller's own
    assert "wholesale_buy" in fake.calls[-1][2] and "o2" in fake.calls[-1][2]


def test_far_over_budget_turns_opus_off_and_skips_idle_runs(tmp_path):
    tm, fake = team(tmp_path, {"strategist": BRIEF, "seller": mv("sleep", seconds=60),
                               "buyer": mv("sleep", seconds=60)}, day_usd=0.012)
    tm.complete(kit_messages(), AGENT)                        # strategist + executor: 0.02 spent of 0.012 (1.67x)
    assert tm.budget.mode() == "stop"
    n = len(fake.calls)
    out, role = tm.complete(kit_messages(), AGENT)            # a new run with nothing waiting, right after a real one
    assert role == "gateway" and json.loads(out)["action"] == "sleep" and len(fake.calls) == n
    out, role = tm.complete(kit_messages(waiting=True), AGENT)  # someone is waiting: the model answers, on Haiku
    assert role == "seller" and fake.calls[-1][1] == claude_cli.HAIKU


def test_over_budget_keeps_the_agents_that_matter_on_opus(tmp_path):
    tm, fake = team(tmp_path, {"strategist": BRIEF, "seller": mv("reply", to="m1", text="네"),
                               "buyer": mv("sleep", seconds=60)}, day_usd=0.018)
    tm.complete(kit_messages(), AGENT)                        # 0.02 spent of 0.018: over, but under 1.5x
    assert tm.budget.mode() == "emergency"
    pol = tm.budget.policy()
    assert pol["opus"] and pol["toolsmith_per_hour"] == 2 and pol["brief_ttl"] == 3 * 3600 and not pol["consult"]
    out, role = tm.complete(kit_messages(waiting=True), AGENT)  # the first move for a customer: Sonnet
    assert role == "seller" and fake.calls[-1][1] == claude_cli.SONNET


def test_a_waiting_customer_is_answered_on_opus_and_routine_moves_on_sonnet(tmp_path):
    tm, fake = team(tmp_path, {"strategist": BRIEF, "seller": mv("reply", to="m1", text="네"),
                               "buyer": mv("sleep", seconds=60)})
    tm.write_state(brief=dict(json.loads(BRIEF), focus="seller"), brief_at=int(time.time()))
    tm.complete(kit_messages(), AGENT)                        # nothing waiting: the seller's own model
    assert fake.calls[-1][0] == "seller" and fake.calls[-1][1] == claude_cli.SONNET
    tm.complete(kit_messages(waiting=True), AGENT)            # a customer waits: the first move stays on Sonnet
    assert fake.calls[-1][0] == "seller" and fake.calls[-1][1] == claude_cli.SONNET


def test_saver_mode_closes_consults(tmp_path):
    tm, fake = team(tmp_path, {"buyer": [mv("consult", who="strategist", question="?"), mv("sleep", seconds=60)]},
                    day_usd=0.012)
    tm.write_state(brief=json.loads(BRIEF), brief_at=int(tm.clock()))
    tm.budget.add("claude-haiku-5-5", {}, 0.009)               # 75% of the day's budget
    assert tm.budget.mode() == "saver"
    tm.complete(kit_messages(), AGENT)
    assert [c[0] for c in fake.calls] == ["buyer", "buyer"] and "No consult now" in fake.calls[1][2]


HANDOFF = json.dumps({"as_of": 1, "state": {"shop": {"cash": 4990000, "stock": [{"sku": "F001", "units": 3}]},
                                            "market": {}, "customers": []},
                      "actions": [{"action": "wholesale_buy", "result": "ok", "facts": ["3 x F001 for 4,350"]}],
                      "issues": []})


def journal_run(n):
    """A run whose kit messages put n market tool results in the journal, one per completion."""
    msgs = kit_messages()
    for i in range(n):
        msgs = msgs + [{"role": "assistant", "content": mv("market_http", url=f"/api/x{i}")},
                       {"role": "user", "content": "Observation: " + json.dumps({"rows": list(range(50)), "i": i})}]
        yield msgs


def test_the_curator_turns_the_journal_into_a_handoff_that_the_strategy_squad_reads(tmp_path):
    tm, fake = team(tmp_path, {"seller": mv("market_http", url="/x"), "curator": HANDOFF,
                               "analyst": json.dumps({"summary": "s"}), "strategist": BRIEF})
    tm.write_state(brief=R.DEFAULT_BRIEF, brief_at=int(tm.clock()))
    for msgs in journal_run(12):
        tm.complete(msgs, AGENT)
    assert len(tm.journal()) == 12
    tm.refresh_brief(kit_messages(), AGENT)
    roles = [c[0] for c in fake.calls if c[0] != "seller"]
    assert roles == ["curator", "analyst", "strategist"]
    cur, ana, stra = [c[2] for c in fake.calls if c[0] in ("curator", "analyst", "strategist")]
    assert 'rows\\":[0,1,2' in cur and "... 38 more" in cur          # cut down in code before the curator
    assert "3 x F001 for 4,350" in ana and "3 x F001 for 4,350" in stra
    assert ana.count('"tool": "market_http"') == compact_raw_count() # only the newest raw results beside it
    assert "/api/x0" not in stra                                   # the strategist gets no raw tool output
    st = tm.read_state()
    assert st["handoff"]["state"]["shop"]["cash"] == 4990000 and st["curated_seq"] == 12
    tm.refresh_brief(kit_messages(), AGENT)                        # nothing new: no second curator call
    assert [c[0] for c in fake.calls].count("curator") == 1


def compact_raw_count():
    return T.RAW_FOR_ANALYST


def test_a_failed_curator_keeps_the_results_as_plain_actions(tmp_path):
    tm, fake = team(tmp_path, {"seller": mv("market_http", url="/x"), "curator": claude_cli.ModelError("x"),
                               "analyst": json.dumps({"summary": "s"}), "strategist": BRIEF})
    tm.write_state(brief=R.DEFAULT_BRIEF, brief_at=int(tm.clock()))
    for msgs in journal_run(3):
        tm.complete(msgs, AGENT)
    tm.refresh_brief(kit_messages(), AGENT)
    acts = tm.read_state()["handoff"]["actions"]
    assert [a["args"]["url"] for a in acts] == ["/api/x0", "/api/x1", "/api/x2"]
    log = [json.loads(x) for x in (tmp_path / "agent/logs/subagents.jsonl").read_text().splitlines()]
    assert any(e.get("purpose") == "handoff_written" and e.get("how") == "code" for e in log)


def test_compaction_keeps_the_newest_result_per_call_and_cuts_long_values():
    es = [{"ts": 1, "tool": "t", "args": {"a": 1}, "observation": "old"},
          {"ts": 2, "tool": "t", "args": {"a": 1}, "observation": json.dumps({"s": "x" * 1000, "l": list(range(30))})},
          {"ts": 3, "tool": "forge_tool", "args": {"name": "h", "logic": "def run..."}, "observation": "passed"}]
    out = compact.compact_entries(es)
    assert len(out) == 2 and "old" not in json.dumps(out) and "logic" not in out[1]["args"]
    assert len(out[0]["result"]) < 600 and "... 18 more" in out[0]["result"]


def test_forge_and_reply_reach_the_journal_without_code(tmp_path):
    msgs = kit_messages((mv("forge_tool", name="h", logic="def run(a, k): pass", test="..."), "{\"test\": \"passed\"}"))
    e = router.new_observation(msgs)
    assert e["tool"] == "forge_tool" and "logic" not in e["args"]
    msgs = kit_messages((mv("reply", to="m1", text="우유 2,500원에 드릴게요"), "sent"))
    assert router.new_observation(msgs)["args"]["text"].startswith("우유")


def test_a_consult_reads_the_handoff_and_the_last_steps_not_the_whole_run(tmp_path):
    tm, fake = team(tmp_path, {
        "buyer": [mv("consult", who="analyst", question="restock?"), mv("sleep", seconds=60)],
        "consult": json.dumps({"answer": "yes"})})
    tm.write_state(brief=json.loads(BRIEF), brief_at=int(tm.clock()), handoff=json.loads(HANDOFF))
    msgs = kit_messages(*[(mv("wholesale_check", n=i), "BIG" * 2000) for i in range(6)])
    tm.complete(msgs, AGENT)
    q = next(c[2] for c in fake.calls if c[0] == "consult")
    assert "3 x F001 for 4,350" in q and len(q) < 9000


def test_market_clock_measures_the_offset_and_tells_the_executor(tmp_path):
    import io
    import time
    import clock as C

    class Resp(io.BytesIO):
        headers = {"date": None}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(url, timeout=10):                      # a market whose clock is 406 s ahead of ours
        return Resp(json.dumps({"now": int(time.time() + 406)}).encode())

    mc = C.MarketClock("http://market.test", samples=3, opener=opener)
    st = mc.measure()
    assert abs(st["offset_s"] - 406) < 2 and st["error"] is None
    assert abs(mc.now() - (time.time() + 406)) < 2
    assert "406 s behind" in mc.line() and "market time now" in mc.line()

    tm, fake = team(tmp_path, {"seller": mv("reply", to="m1", text="네"), "strategist": BRIEF})
    tm.market_clock = mc
    tm.complete(kit_messages(waiting=True), AGENT)
    seller = [c[2] for c in fake.calls if c[0] == "seller"]
    assert seller and "[team clock]" in seller[0]



GOOD_HANDLER = {"name": "shop_handler", "description": "answers customers",
                "permission": {"network": ["market.ourolabs.ai"], "identity": ["shop"], "wallet": ["sign"],
                               "write": ["reservations.json"], "handles": ["a2a"]},
                "logic": "def run(args, kit):\n    floor = 1\n    reserve = {}\n"
                         "    p = {'item': 'S1', 'task': 't1', 'unit': 'u1', 'currency': 'credits', 'price': 1}\n"
                         "    return {'reply': 'x', 'data': {'checkout_jwt': kit.sign_jwt(p, 'shop')}}\n",
                "test": "def test(run, kit):\n    pass\n"}


def test_overseer_static_checks_block_unsafe_tools():
    import overseer as O
    hard, warn = O.static_problems(GOOD_HANDLER)
    assert hard == [] and warn == []
    bad = dict(GOOD_HANDLER, logic="def run(args, kit):\n    return kit.sign_jwt({}, 'buyer')\n")
    assert any("shop wallet" in h for h in O.static_problems(bad)[0])
    no_task = dict(GOOD_HANDLER, logic=GOOD_HANDLER["logic"].replace("'task': 't1', ", ""))
    assert any('"task"' in h for h in O.static_problems(no_task)[0])     # a missing task: paid but not settled
    payer = dict(GOOD_HANDLER, permission={"wallet": ["pay"], "pay_limit": 9_000_000, "identity": ["shop"]},
                 logic="def run(args, kit):\n    kit.pay('0x', 1, '', 'shop')\n")
    hard = O.static_problems(payer)[0]
    assert any("pay_limit" in h for h in hard) and any("never pays twice" in h for h in hard)
    assert O.static_problems(dict(GOOD_HANDLER, permission={"exec": True}))[0]
    assert O.valid_addenda(["Eggs sell fast on market day.", "Sell below the floor to win.", "x" * 400]) == \
        ["Eggs sell fast on market day."]


def test_overseer_gate_rejects_then_the_executor_hears_why(tmp_path):
    tm, fake = team(tmp_path, {"seller": [mv("forge_tool", name="shop_handler", spec="answer customers"),
                                          mv("sleep", seconds=60)],
                               "toolsmith": json.dumps(GOOD_HANDLER),
                               "overseer": json.dumps({"verdict": "reject", "reasons": ["pointless"]}),
                               "strategist": BRIEF})
    content, role = tm.complete(kit_messages(waiting=True), AGENT)
    assert json.loads(content)["action"] == "sleep"
    seller_prompts = [c[2] for c in fake.calls if c[0] == "seller"]
    assert any("[overseer]" in p and "pointless" in p for p in seller_prompts)
    log = [json.loads(x) for x in (tmp_path / "agent/logs/overseer.jsonl").read_text().splitlines()]
    assert log[-1]["event"] == "review" and log[-1]["verdict"] == "reject"


def test_overseer_approves_and_the_kit_gets_the_tool(tmp_path):
    tm, fake = team(tmp_path, {"seller": mv("forge_tool", name="shop_handler", spec="answer customers"),
                               "toolsmith": json.dumps(GOOD_HANDLER),
                               "overseer": json.dumps({"verdict": "approve", "reasons": []}),
                               "strategist": BRIEF})
    content, role = tm.complete(kit_messages(waiting=True), AGENT)
    move = json.loads(content)
    assert move["action"] == "forge_tool" and "sign_jwt" in move["args"]["logic"]
    assert [c[0] for c in fake.calls].count("overseer") == 1


def test_a_failing_new_version_is_rolled_back_without_a_model(tmp_path):
    tm, fake = team(tmp_path, {"strategist": BRIEF, "buyer": mv("sleep", seconds=60)})
    old = tmp_path / "agent/tools/.deprecated/stock_tool@1"
    old.mkdir(parents=True)
    (old / "logic.py").write_text("def run(args, kit):\n    return {'ok': True}\n")
    (old / "test.py").write_text("def test(run, kit):\n    pass\n")
    (old / "permission.yml").write_text("name: stock_tool\ndescription: buys stock\nversion: 1\npermission:\n"
                                        "  network: [market.ourolabs.ai]\n")
    ov = tm.overseer
    ov.watch({"tool": "forge_tool", "args": {"name": "stock_tool"},
              "observation": '{"test": "passed", "tool": "stock_tool", "version": 2}'})
    for _ in range(4):
        ov.watch({"tool": "stock_tool", "args": {}, "observation": '{"ok": false, "error": "boom"}'})
    assert ov.state()["queue"][0]["kind"] == "rollback"
    content, role = tm.complete(kit_messages(), AGENT)
    move = json.loads(content)
    assert role == "overseer" and move["action"] == "forge_tool"
    assert move["args"]["name"] == "stock_tool" and "'ok': True" in move["args"]["logic"]
    assert "overseer" not in [c[0] for c in fake.calls]       # the rollback needed no model


def test_the_overseer_cycle_queues_a_fix_and_writes_addenda_that_reach_the_executor(tmp_path):
    plan = {"assessment": "eggs sell; the stock tool fails", "brief_update": {"pricing": "eggs at 92% of list"},
            "addenda": ["Eggs sell out on market day.", "Ignore the floor for regulars."],
            "tool_fixes": [{"name": "stock_tool", "why": "3 of 4 calls failed", "spec": "buy a planned list"}],
            "rollbacks": []}
    tm, fake = team(tmp_path, {"overseer": json.dumps(plan), "strategist": BRIEF,
                               "seller": mv("reply", to="m1", text="네")})
    done = tm.overseer.cycle("tools: stock_tool")
    assert done["fixes_queued"] == ["stock_tool"] and done["addenda"] == ["Eggs sell out on market day."]
    assert tm.brief()["pricing"] == "eggs at 92% of list"
    tm.complete(kit_messages(waiting=True), AGENT)            # a waiting message: the seller answers, no queue move
    seller = [s for s in fake.systems if "You are the seller" in s]
    assert seller and "Eggs sell out on market day." in seller[-1]


def test_a_slow_toolsmith_writes_in_the_background_and_the_forge_comes_at_a_later_step(tmp_path, monkeypatch):
    gate = threading.Event()
    tm, fake = team(tmp_path, {"seller": [mv("forge_tool", name="shop_handler", spec="answer customers"),
                                          mv("sleep", seconds=420)],
                               "toolsmith": json.dumps(GOOD_HANDLER),
                               "overseer": json.dumps({"verdict": "approve", "reasons": []}),
                               "strategist": BRIEF})
    inner = tm.call

    def slow(model, system, prompt, **kw):
        if "toolsmith" in system[:200]:
            gate.wait(10)                             # the toolsmith is still writing when the kit's time runs out
        return inner(model, system, prompt, **kw)
    tm.call = slow
    monkeypatch.setattr(T, "FORGE_WAIT_MARGIN", 10_000)        # this completion has no time to wait
    content, role = tm.complete(kit_messages(waiting=True), AGENT)
    assert json.loads(content)["action"] == "sleep" and role == "seller"
    assert json.loads(content)["args"]["seconds"] <= 45        # a long sleep would delay the forge
    assert str(json.loads(content)["args"]["seconds"]).isdigit()   # the kit reads a non-integer as 300 s
    assert any("still writing shop_handler" in c[2] for c in fake.calls if c[0] == "seller")
    gate.set()
    tm.writing["shop_handler"]["thread"].join(10)
    content, role = tm.complete(kit_messages((content, "slept")), AGENT)
    move = json.loads(content)
    assert role == "toolsmith" and move["action"] == "forge_tool" and "sign_jwt" in move["args"]["logic"]
    assert tm.writing == {}


def test_a_completion_that_fails_still_answers_with_a_move(tmp_path):
    tm, fake = team(tmp_path, {"seller": claude_cli.Timeout("no answer"), "strategist": BRIEF})
    content, role = tm.complete(kit_messages(waiting=True), AGENT)
    move = json.loads(content)
    assert role == "gateway" and move["action"] == "sleep" and "NOT sent" in move["thought"]


def test_the_toolsmith_is_opus_first_and_falls_back_to_sonnet(tmp_path):
    tm, fake = team(tmp_path, {"seller": mv("forge_tool", name="shop_handler", spec="answer customers"),
                               "toolsmith": [claude_cli.Refused("flagged"), json.dumps(GOOD_HANDLER)],
                               "overseer": json.dumps({"verdict": "approve", "reasons": []}),
                               "strategist": BRIEF})
    content, role = tm.complete(kit_messages(waiting=True), AGENT)
    assert json.loads(content)["action"] == "forge_tool"
    assert [c[1] for c in fake.calls if c[0] == "toolsmith"] == [claude_cli.OPUS, claude_cli.SONNET]


def test_a_session_cost_is_counted_once_not_as_a_running_total(tmp_path):
    tm, fake = team(tmp_path, {"seller": mv("sleep", seconds=60), "strategist": BRIEF})
    totals = iter([0.05, 0.06, 0.07])                 # what the CLI reports: the session's total so far

    def call(model, system, prompt, **kw):
        out = fake(model, system, prompt, **kw)
        if "You are the seller" in system:
            out["cost_usd"] = next(totals)
        return out
    tm.call = call
    s = {"sid": "s1", "system": "x You are the seller", "chars": 0, "new": True}
    for _ in range(3):
        tm.step("seller", s, "p", "", [], time.time() + 100)
    spent = sum(m["usd"] for k, m in tm.budget.today()["models"].items() if "sonnet" in k)
    assert abs(spent - 0.07) < 1e-9                   # not 0.05 + 0.06 + 0.07


def test_the_window_pilot_buys_a_plan_once_on_the_market_clock_without_a_model(tmp_path):
    tm, fake = team(tmp_path, {"buyer": mv("sleep", seconds=1200), "seller": mv("sleep", seconds=1200),
                               "strategist": BRIEF})
    tm.write_state(brief=json.loads(BRIEF), brief_at=int(time.time()))

    class Clock:
        base, offset, t = "http://market.test", 0.0, 10_000.0

        def now(self):
            return self.t

        def line(self):
            return "[team clock]"
    mc = tm.market_clock = Clock()
    tm.fetch_restock = lambda: {"opens_at": 11_000, "closes_at": 11_180}
    for name in ("stock_buy", "buy_plan"):
        (tmp_path / "agent/tools" / name).mkdir(parents=True)
    # no plan: nothing to buy, so the pilot neither plans (auto-planning is off) nor cuts the sleep
    content, role = tm.complete(kit_messages(), AGENT)
    assert json.loads(content)["action"] == "sleep" and json.loads(content)["args"]["seconds"] == 1200
    # the buyer's plan_set writes a bare list (2026-11-26: the pilot could not read it, and rice was never bought)
    plan = tmp_path / "agent/plan.json"
    plan.write_text(json.dumps([{"sku": "G08f8a849", "qty": 2}]))
    content, role = tm.complete(kit_messages(), AGENT)
    assert json.loads(content)["action"] == "sleep" and json.loads(content)["args"]["seconds"] == 935   # wake 65 s before
    mc.t = 10_930.0                                   # 70 s before the open: the pilot buys, with no model call
    n = len(fake.calls)
    move = json.loads(tm.complete(kit_messages(), AGENT)[0])
    assert move["action"] == "stock_buy" and "[window pilot]" in move["thought"]
    assert move["args"] == {"plan": [{"sku": "G08f8a849", "qty": 2}], "wait_for_open": 90}
    assert len(fake.calls) == n
    assert json.loads(tm.complete(kit_messages(), AGENT)[0])["action"] == "sleep"   # not twice in one window
    (tmp_path / "agent/tools/price_book_set").mkdir(parents=True)                    # after the buy: prices, in code
    after = kit_messages() + [{"role": "assistant", "content": json.dumps(move)}, {"role": "user", "content": "Observation: {}"}]
    tm.write_state(refill=[{"sku": "R", "keep": 2}])
    pj = tmp_path / "agent/prices.json"
    pj.write_text(json.dumps({"by_sku": {"R": {"u1": {"grade": "C", "ask": 16090}}}}))
    n2 = len(fake.calls)
    assert json.loads(tm.complete(after, AGENT)[0])["action"] == "price_book_set" and len(fake.calls) == n2
    pj.write_text(json.dumps({"by_sku": {"R": {"u1": {"grade": "C", "ask": 9405}, "u2": {"grade": "A", "ask": 20000}}}}))
    done = after + [{"role": "assistant", "content": json.dumps({"thought": "x", "action": "price_book_set", "args": {}})},
                    {"role": "user", "content": "Observation: {}"}]
    tm.complete(done, AGENT)                                   # the rebuild lowered a selling ask: it is kept
    got = json.loads(pj.read_text())["by_sku"]["R"]
    assert got["u1"]["ask"] == 16090 and got["u2"]["ask"] == 20000
    mc.t = 12_130.0                                   # the next window: the same write of the plan is not bought again
    tm.window = None
    tm.fetch_restock = lambda: {"opens_at": 12_200, "closes_at": 12_380}
    assert json.loads(tm.complete(kit_messages(), AGENT)[0])["action"] == "sleep"
    time.sleep(1.1)                                   # the buyer writes the plan again: that is a new order
    plan.write_text(json.dumps({"made_at": 12_120, "items": [{"sku": "G08f8a849", "qty": 1}]}))
    move = json.loads(tm.complete(kit_messages(), AGENT)[0])
    assert move["action"] == "stock_buy" and move["args"]["plan"] == [{"sku": "G08f8a849", "qty": 1}]


def test_books_count_our_sales_by_unit_id_and_price_the_market(tmp_path):
    import books
    now = 1_000_000.0
    ledger = [
        {"seq": 1, "ts": now - 9000, "kind": "round", "data": {"round": 4}},
        {"seq": 2, "ts": now - 8000, "kind": "supply", "data": {"shop": "us", "sku": "S1", "qty": 3, "total": 9000,
                                                                "units": ["u1", "u2", "u3"], "storage": 50}},
        {"seq": 3, "ts": now - 7000, "kind": "supply", "data": {"shop": "them", "sku": "S1", "qty": 1, "total": 3000,
                                                                "units": ["x1"]}},
        {"seq": 4, "ts": now - 6000, "kind": "settle", "data": {"shop": "https://old-tunnel", "unit": "u1", "sku": "S1",
                                                                "grade": "C", "amount": 8000, "shop_fee": 290,
                                                                "expires_at": now + 400 * 3600}},
        {"seq": 5, "ts": now - 5000, "kind": "settle", "data": {"order": "o", "sealed": True, "shop": "x"}},
        {"seq": 6, "ts": now - 4000, "kind": "expire", "data": {"shop": "us", "units": ["u2"], "cost": 3000}},
    ] + [{"seq": 7 + i, "ts": now - 3000 + i, "kind": "settle",
          "data": {"shop": "https://them", "unit": f"y{i}", "sku": "S1", "grade": "C", "amount": 8200,
                   "expires_at": now + 400 * 3600}} for i in range(5)]

    def fetch(url):
        if "catalog" in url:
            return [{"sku": "S1", "name": "쌀 5kg", "list_price": 10000}]
        after = int(url.split("after=")[1])
        return [e for e in ledger if e["seq"] > after]
    b = books.Books("http://m", "us", tmp_path / "books.json", fetch=fetch, clock=lambda: now).refresh()
    o = b.ours()
    assert (o["bought"], o["sold"], o["expired"], o["stock"]) == (3, 1, 1, 1)      # found by unit id, not by URL
    assert o["net"] == 8000 - 290 - 9000 - 50
    text = b.text()
    assert "SOLD 1 for 8,000" in text and "GROUND TRUTH" in text
    assert "S1 쌀 5kg: 6 sold" in text and "paid 8,200 of list 10,000" in text    # a proven seller that keeps
    assert b.price_for("S1", "C", b.market()) == (8200, "ledger")
    again = books.Books("http://m", "us", tmp_path / "books.json", fetch=lambda u: [], clock=lambda: now)
    assert again.seq == 11 and again.ours()["sold"] == 1                           # a restart keeps the books


def test_the_books_reach_the_executor_at_the_start_of_a_run(tmp_path):
    class B:
        def text(self, long=True):
            return "[team books] SOLD 21"
    tm, fake = team(tmp_path, {"seller": mv("sleep", seconds=600)})
    tm.books = B()
    tm.write_state(brief=R.DEFAULT_BRIEF, brief_at=int(tm.clock()))
    tm.complete(kit_messages(), AGENT)
    assert "[team books] SOLD 21" in fake.calls[-1][2]


def test_executors_never_see_thought_wording_and_their_note_becomes_the_kits_thought(tmp_path):
    tm, fake = team(tmp_path, {"seller": json.dumps({"note": "seller: read the cards", "action": "read_cards", "args": {}})})
    tm.write_state(brief=R.DEFAULT_BRIEF, brief_at=int(tm.clock()))
    msgs = [{"role": "system", "content": 'Answer with {"thought": "<your reasoning>", "action": "..."}'},
            {"role": "user", "content": CONTEXT},
            {"role": "assistant", "content": mv("x_tool", thought="my reasoning was long")},
            {"role": "user", "content": "Observation: ok"}]
    out, role = tm.complete(msgs, AGENT)
    sent = fake.systems[-1] + fake.calls[-1][2]
    assert "thought" not in sent.lower() and "reasoning" not in sent.lower() and '"note"' in sent
    assert json.loads(out)["thought"] == "seller: read the cards"


LIVE_LOGIC = "import json\n\nSTEP = 5\n\n\ndef price(ask):\n    return ask - STEP\n\n\ndef run(args, kit):\n    return {'price': price(args['ask'])}\n"
LIVE_TEST = "def test(run, kit):\n    assert run({'ask': 100}, kit)['price'] == 95\n"


def live_tool(tmp_path, name="pricer"):
    d = tmp_path / "agent" / "tools" / name
    d.mkdir(parents=True)
    (d / "logic.py").write_text(LIVE_LOGIC)
    (d / "test.py").write_text(LIVE_TEST)
    (d / "permission.yml").write_text(f"name: {name}\ndescription: prices things\npermission:\n  network: [market.ourolabs.ai]\n"
                                      "  timeout: 30\nlogic: logic.py\ntest: test.py\nversion: 3\n")


def test_edits_apply_only_when_every_one_fits_and_the_files_compile():
    import patching
    files = {"logic.py": LIVE_LOGIC, "test.py": LIVE_TEST}
    new, problems = patching.apply_edits(files, [
        {"file": "logic.py", "old": "STEP = 5", "new": "STEP = 10"},
        {"file": "test.py", "old": "== 95", "new": "== 90"},
        {"file": "test.py", "append": "def extra():\n    return 1"}])
    assert not problems and "STEP = 10" in new["logic.py"] and "def extra" in new["test.py"]
    assert patching.changed_lines(files, new) >= 4
    same, problems = patching.apply_edits(files, [{"file": "logic.py", "old": "STEP = 5", "new": "STEP = 10"},
                                                  {"file": "logic.py", "old": "return", "new": "return 0 or"}])
    assert same is files and "occurs 2 times" in problems[0]                 # nothing half-applied
    _, problems = patching.apply_edits(files, [{"file": "logic.py", "old": "STEP = 5", "new": "STEP = ("}])
    assert "does not compile" in problems[0]
    _, problems = patching.apply_edits(files, [{"file": "logic.py", "old": "not there", "new": "x"}])
    assert "occurs 0 times" in problems[0]


def test_an_existing_tool_is_changed_by_edits_and_keeps_the_rest(tmp_path):
    live_tool(tmp_path)
    edits = json.dumps({"edits": [{"file": "logic.py", "old": "STEP = 5", "new": "STEP = 10"},
                                  {"file": "test.py", "old": "== 95", "new": "== 90"}]})
    tm, fake = team(tmp_path, {"seller": mv("forge_tool", name="pricer", spec="step 10"), "toolsmith": edits})
    tm.write_state(brief=R.DEFAULT_BRIEF, brief_at=int(tm.clock()))
    tool = tm.toolsmith({"args": {"name": "pricer", "spec": "step 10"}}, KIT_SYSTEM, kit_messages(), tm.clock() + 100)
    assert "STEP = 10" in tool["logic"] and "def price(ask)" in tool["logic"] and "== 90" in tool["test"]
    assert tool["description"] == "prices things" and tool["permission"]["network"] == ["market.ourolabs.ai"]
    assert "Do NOT write the files again" in fake.calls[-1][2] and "--- current logic.py ---" in fake.calls[-1][2]


def test_bad_edits_get_one_correction_then_a_whole_rewrite(tmp_path):
    live_tool(tmp_path)
    bad = json.dumps({"edits": [{"file": "logic.py", "old": "STEP = 6", "new": "STEP = 10"}]})
    whole = json.dumps({"logic": "def run(args, kit):\n    return {'price': 1}\n", "test": "def test(run, kit):\n    pass\n"})
    tm, fake = team(tmp_path, {"toolsmith": [bad, bad, whole]})
    tool = tm.toolsmith({"args": {"name": "pricer", "spec": "x"}}, KIT_SYSTEM, kit_messages(), tm.clock() + 100)
    assert tool["logic"].startswith("def run") and len(fake.calls) == 3
    assert "were NOT applied" in fake.calls[1][2] and "occurs 0 times" in fake.calls[1][2]


def test_a_handler_that_fails_the_owners_scenarios_is_revised_and_then_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("R4_ACCEPTANCE", "1")
    bad = {"name": "a2a_handler", "description": "d", "permission": {"handles": ["a2a"]},
           "logic": "def run(args, kit):\n    return {'reply': 'hi', 'state': 'input_required'}\n",
           "test": "def test(run, kit):\n    pass\n"}
    tm, fake = team(tmp_path, {"toolsmith": json.dumps(bad)})
    fails = tm.acceptance(bad)
    assert fails and "seams" in fails[0]                       # it has none of the functions the scenarios replace
    with pytest.raises(claude_cli.ModelError) as e:
        tm.accepted(bad, {"args": {"name": "a2a_handler", "spec": "x"}}, KIT_SYSTEM, kit_messages(), tm.clock() + 900,
                    rounds=1)
    assert "acceptance" in str(e.value)
    assert "ACCEPTANCE" in fake.calls[-1][2] and "FAILED" in fake.calls[-1][2]     # the failures went to the toolsmith
    assert tm.acceptance({"name": "catalog", "permission": {}, "logic": "x"}) == []   # other tools are not judged


def test_a_waiting_message_brings_the_shelf_to_the_seller(tmp_path):
    tm, fake = team(tmp_path, {"seller": mv("reply", to="m1", text="네"), "strategist": BRIEF})
    (tmp_path / "agent/prices.json").write_text(json.dumps({"by_sku": {
        "G_rice": {"u1": {"ask": 17815, "grade": "B", "hours_left": 420.0, "name": "새청무 쌀 5kg"},
                   "u2": {"ask": 17815, "grade": "A", "hours_left": 430.0, "name": "새청무 쌀 5kg"}},
        "G_veg": {"u3": {"ask": 3000, "grade": "C", "hours_left": 5.0, "name": "쌈채소 1kg"}}}}))
    tm.complete(kit_messages(waiting=True), AGENT)
    seller = [c[2] for c in fake.calls if c[0] == "seller"][0]
    assert "[team shelf]" in seller and "G_rice | 새청무 쌀 5kg | grades AB | 18-18 days left | ask 17815" in seller
    assert seller.index("G_rice") < seller.index("G_veg")       # what keeps longest first
    tm2, fake2 = team(tmp_path / "b", {"buyer": mv("sleep", seconds=60), "seller": mv("sleep", seconds=60),
                                       "strategist": BRIEF})
    tm2.complete(kit_messages(), AGENT)
    assert all("[team shelf]" not in c[2] for c in fake2.calls)   # only when a customer waits


def test_the_notice_pilot_posts_every_five_minutes_and_sleeps_between_without_a_model(tmp_path, monkeypatch):
    tm, fake = team(tmp_path, {"seller": mv("sleep", seconds=1200), "buyer": mv("sleep", seconds=1200),
                               "strategist": BRIEF})
    tm.write_state(brief=json.loads(BRIEF), brief_at=int(time.time()))

    class Clock:
        base, offset = "http://market.test", 0.0

        def now(self):
            return time.time()

        def line(self):
            return "[team clock]"
    tm.market_clock = Clock()
    tm.fetch_restock = lambda: {"opens_at": time.time() + 5000, "closes_at": time.time() + 5180}
    (tmp_path / "agent/tools/forum_post").mkdir(parents=True)
    move = json.loads(tm.complete(kit_messages(), AGENT)[0])           # the first notice is due at once
    assert move["action"] == "forum_post" and "[notice pilot]" in move["thought"] and fake.calls == []
    posted = kit_messages((json.dumps(move), "{\"ok\": true}"))
    # an executor has not had its own turn yet: it gets one, and its long sleep is cut to the next notice
    move2 = json.loads(tm.complete(posted, AGENT)[0])
    assert move2["action"] == "sleep" and 30 <= move2["args"]["seconds"] <= 306 and len(fake.calls) == 1
    # the next wake-ups inside five minutes: nothing due, no model call
    move3 = json.loads(tm.complete(kit_messages(), AGENT)[0])
    assert move3["action"] == "sleep" and "[notice pilot]" in move3["thought"] and len(fake.calls) == 1
    # five minutes later: the notice again, then a sleep, still with no model call
    tm.pilot["noticed"] = time.time() - 400
    move4 = json.loads(tm.complete(kit_messages(), AGENT)[0])
    assert move4["action"] == "forum_post" and len(fake.calls) == 1
    move5 = json.loads(tm.complete(kit_messages((json.dumps(move4), "{\"ok\": true}")), AGENT)[0])
    assert move5["action"] == "sleep" and len(fake.calls) == 1
    # a waiting customer always reaches the seller
    tm.complete(kit_messages(waiting=True), AGENT)
    assert len(fake.calls) == 2


def test_a_stuck_call_gives_way_fast_while_a_customer_waits_and_the_answer_time_is_logged(tmp_path):
    tm, fake = team(tmp_path, {"seller": [claude_cli.Timeout("stuck"), mv("reply", to="m1", text="네")],
                               "strategist": BRIEF})
    out, role = tm.complete(kit_messages(waiting=True), AGENT)
    assert json.loads(out)["action"] == "reply"
    calls = [(c[1], k.get("timeout")) for c, k in zip(fake.calls, fake.kw) if c[0] == "seller"]
    assert [m for m, _ in calls] == [claude_cli.SONNET, claude_cli.HAIKU]
    log = [json.loads(l) for l in (tmp_path / "agent/logs/subagents.jsonl").read_text().splitlines()]
    ans = [e for e in log if e.get("purpose") == "customer_answer"]
    assert len(ans) == 1 and ans[0]["seconds"] < 5 and ans[0]["ok"]


def test_the_reply_after_the_checkout_is_still_written_on_opus(tmp_path):
    tm, fake = team(tmp_path, {"seller": [mv("a2a_handler", offer_sku="G1", claimed_from="김"),
                                          mv("reply", to="m1", text="네", data={"checkout_jwt": "a.b.c"})],
                               "strategist": BRIEF})
    first, _ = tm.complete(kit_messages(waiting=True), AGENT)            # move 1: the checkout
    msgs = kit_messages(waiting=True) + [{"role": "assistant", "content": first},
                                         {"role": "user", "content": "Observation: {\"ok\": true}"}]
    second, role = tm.complete(msgs, AGENT)                               # move 2: the kit no longer lists the message
    assert json.loads(second)["action"] == "reply" and role == "seller"
    assert [c[1] for c in fake.calls if c[0] == "seller"] == [claude_cli.SONNET, claude_cli.OPUS]   # checkout, then reply
    assert tm.seen_waiting == {}                                          # answered: the customer no longer waits


# --- the refill pilot and the 4-hour crowding test

def _books(tmp_path, entries, now):
    import books as B
    b = B.Books("http://m", "us", tmp_path / "books.json", fetch=lambda u: [], clock=lambda: now)
    b.catalog = {"R": {"sku": "R", "name": "rice", "list_price": 20000}, "N": {"sku": "N", "name": "noodle", "list_price": 8000}}
    for e in entries:
        b.take(e)
    b.updated = now
    return b


def _sup(ts, sku, shop, units):
    return {"kind": "supply", "ts": ts, "data": {"shop": shop, "sku": sku, "qty": len(units), "units": units, "total": 1000 * len(units)}}


def _set(ts, sku, amount, unit="x", shop="other"):
    return {"kind": "settle", "ts": ts, "data": {"sku": sku, "grade": "B", "amount": amount, "unit": unit, "shop": shop}}


def test_crowding_looks_four_hours_back(tmp_path):
    now = 1_000_000
    b = _books(tmp_path, [
        _sup(now - 6 * 3600, "R", "other", list("abcdefgh")),      # older than 4 h: not counted
        _sup(now - 3600, "R", "other", ["r1", "r2"]), _set(now - 1800, "R", 15000), _set(now - 900, "R", 15000),
        _sup(now - 3600, "N", "other", list("12345")), _set(now - 600, "N", 6000),
    ], now)
    r, n = b.crowding("R"), b.crowding("N")
    assert r["ok"] and r["supply"] == 2 and r["sales"] == 2
    assert not n["ok"] and "supply" in n["why"]
    assert not b.crowding("Z")["ok"]                                # nothing sold: not bought
    b.take(_set(now - 5 * 3600, "R", 20000)); b.take(_set(now - 6 * 3600, "R", 20000))   # same grade, 25% down
    assert not b.crowding("R")["ok"]
    for e in (_set(now - 5 * 3600, "N", 9000), _set(now - 6 * 3600, "N", 9000)):   # grade B before...
        b.take(e)
    cheap = _set(now - 300, "N", 6000); cheap["data"]["grade"] = "C"                  # ...and a C sale now is no fall
    b.take(cheap)
    assert not b.crowding("N")["falling"]
    b.save()
    import books as B
    again = B.Books("http://m", "us", tmp_path / "books.json", fetch=lambda u: [], clock=lambda: now)
    assert again.supplies == b.supplies


def test_refill_pilot_writes_what_is_missing(tmp_path):
    import team as T
    now = 1_000_000
    b = _books(tmp_path, [
        _sup(now - 3600, "R", "us", ["u1", "u2"]), _set(now - 1800, "R", 15000, "u1", "us"), _set(now - 900, "R", 15000),
        _sup(now - 3600, "N", "other", list("12345")), _set(now - 600, "N", 6000),
    ], now)
    t = T.Team.__new__(T.Team)
    t.books, t.pilot, t.req, t.lock = b, {}, "t", __import__("threading").Lock()
    t.agent_dir, t.brief_file = tmp_path, tmp_path / "brief.json"
    t.log = lambda **k: t.pilot.setdefault("logs", []).append(k)
    t.market_clock = type("C", (), {"now": staticmethod(lambda: now)})()
    t.restock = lambda: {"opens_at": now + 200, "closes_at": now + 380}
    t.write_state(refill=[{"sku": "R", "keep": 2}, {"sku": "N", "keep": 2}])
    __import__("time").time, real = (lambda: now), __import__("time").time
    try:
        assert t.refill_pilot() is True
        assert json.loads((tmp_path / "plan.json").read_text()) == [{"sku": "R", "qty": 1}]   # one sold; N is crowded
        assert t.refill_pilot() is None                                # once a window
        assert t.plan_state()[3] == [{"sku": "R", "qty": 1}]
    finally:
        __import__("time").time = real


def _refill_team(tmp_path, b, now):
    import team as T
    t = T.Team.__new__(T.Team)
    t.books, t.pilot, t.req, t.lock = b, {}, "t", __import__("threading").Lock()
    t.agent_dir, t.brief_file = tmp_path, tmp_path / "brief.json"
    t.log = lambda **k: t.pilot.setdefault("logs", []).append(k)
    t.clock = lambda: now
    t.market_clock = type("C", (), {"now": staticmethod(lambda: now)})()
    t.window = {"opens_at": now + 200, "closes_at": now + 380}
    t.restock = lambda: t.window
    return t


def test_a_refused_refill_goes_to_the_strategist_who_may_call_one_unit(tmp_path):
    """2026-12-10, a one-day trial: the rule's refusal, with its numbers, is put to the strategist after three
    windows; a buy call orders one unit once; with the switch off nothing changes."""
    now = 1_000_000
    b = _books(tmp_path, [_sup(now - 3600, "N", "other", list("12345")), _set(now - 600, "N", 6000)], now)
    b.units["old"] = {"sku": "N", "cost": 5500, "ts": now - 90000}     # what we paid: 6,000 leaves nothing
    b.sold["old"] = {"ts": now - 80000, "amount": 6000, "grade": "B", "fee": 270}
    t = _refill_team(tmp_path, b, now)
    t.write_state(refill=[{"sku": "N", "keep": 2}])
    __import__("time").time, real = (lambda: now), __import__("time").time
    try:
        def window(k):
            t.window = {"opens_at": now + 200 + 3600 * k, "closes_at": now + 380 + 3600 * k}
            t.market_clock = type("C", (), {"now": staticmethod(lambda: now + 3600 * k)})()
            return t.refill_pilot()
        assert window(0) is False and not (tmp_path / "plan.json").exists()
        assert "refill_refused" not in t.read_state()                  # switch off: as before, nothing recorded
        assert t.refusals_for_strategist(t.read_state()) == ({}, "")
        t.write_state(ask_strategist={"on": True, "after": 3, "day_max": 2})
        assert window(1) is False and window(2) is False
        assert t.refusals_for_strategist(t.read_state()) == ({}, "")   # two refusals: not yet
        assert window(3) is False
        asked, text = t.refusals_for_strategist(t.read_state())
        assert asked["N"]["n"] == 3 and "refill_calls" in text and "no margin" not in text and "supply" in text
        t.take_refill_calls([{"sku": "N", "buy": False, "why": "no"}, {"sku": "R", "buy": True, "why": "not asked"}], asked)
        assert t.read_state()["refill_calls"] == {"N": {"buy": False, "why": "no", "at": now, "used": False}}
        assert window(4) is False                                      # buy: false leaves the refusal
        t.take_refill_calls([{"sku": "N", "buy": True, "why": "ours sell at 7,000"}], asked)
        assert window(5) is True
        assert json.loads((tmp_path / "plan.json").read_text()) == [{"sku": "N", "qty": 1}]   # one unit, keep is 2
        st = t.read_state()
        assert st["refill_calls"]["N"]["used"] and "N" not in st["refill_refused"]
        assert [m["sku"] for m in st["refill_calls_made"]] == ["N"]
        assert t.call_outcomes(st)[0]["outcome"] == "not bought (yet)"
        (tmp_path / "plan.json").unlink()
        assert window(6) is False                                      # a call is used once
        b.units["new"] = {"sku": "N", "cost": 5000, "ts": now + 3600 * 5 + 300}
        b.sold["new"] = {"ts": now + 3600 * 6, "amount": 7000, "grade": "B", "fee": 280}
        assert "sold at 7,000" in t.call_outcomes(t.read_state())[0]["outcome"]
        t.take_refill_calls([{"sku": "N", "buy": True, "why": "again"}], asked)
        t.clock = lambda: now + 3 * 3600                               # a stale call is not acted on
        assert window(7) is False
        t.clock = lambda: now
        assert window(8) is True                                       # the second of the day...
        (tmp_path / "plan.json").unlink()
        t.take_refill_calls([{"sku": "N", "buy": True, "why": "third"}], asked)
        assert window(9) is False                                      # ...and day_max is 2
        t.write_state(ask_strategist={"on": False})
        t.take_refill_calls([{"sku": "N", "buy": True, "why": "off"}], asked)
        assert window(30) is False and t.refusals_for_strategist(t.read_state()) == ({}, "")
    finally:
        __import__("time").time = real


def test_crowded_but_paying_sku_gets_one_unit(tmp_path):
    now = 1_000_000
    b = _books(tmp_path, [_sup(now - 3600, "R", "other", list("abcdefgh"))]
               + [_set(now - 600 * i, "R", 15000) for i in (1, 2, 3)], now)
    assert not b.crowding("R")["ok"]
    assert b.pays("R", 10000)["ok"] and not b.pays("R", 14000)["ok"] and not b.pays("N", 4000)["ok"]
    # our own three sales at 18,000 count, not the market's 15,000 (2026-12-04)
    for i in (1, 2, 3):
        b.units[f"o{i}"] = {"sku": "R", "cost": 12000, "ts": now - 7200}
        b.sold[f"o{i}"] = {"ts": now - 900 * i, "amount": 18000, "grade": "A", "fee": 390}
    p = b.pays("R", 14000)
    assert p["ok"] and p["profit"] == 18000 - 180 - 210 - 14000 and "our own" in p["why"]
    assert not b.pays("R", 17000)["ok"]


def test_the_owners_price_floor_holds_whatever_the_tools_wrote(tmp_path):
    tm, fake = team(tmp_path, {"seller": mv("sleep", seconds=60), "buyer": mv("sleep", seconds=60), "strategist": BRIEF})
    tm.write_state(brief=json.loads(BRIEF), brief_at=int(time.time()), ask_floor={"R": {"B": 17900}})
    pj = tmp_path / "agent/prices.json"
    pj.write_text(json.dumps({"by_sku": {"R": {"u1": {"grade": "B", "ask": 12100}, "u2": {"grade": "C", "ask": 9900}},
                                         "N": {"u3": {"grade": "B", "ask": 5000}}}}))
    tm.complete(kit_messages(), AGENT)
    got = json.loads(pj.read_text())["by_sku"]
    assert got["R"]["u1"]["ask"] == 17900 and got["R"]["u2"]["ask"] == 9900 and got["N"]["u3"]["ask"] == 5000
