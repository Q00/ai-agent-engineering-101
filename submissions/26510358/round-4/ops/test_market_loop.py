import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import hermes_loop as loop
import llm_shim as shim
import market_clock
import harness_check
import rank_review
import scenario_check


class MarketLoopTest(unittest.TestCase):
    def test_repeated_expensive_lots_yield_the_first_quote_to_a_proven_shortage(self):
        window = 12000
        def buy(sku):
            return {"action": "pay_guard", "args": {"mode": "buy", "sku": sku, "item": sku, "qty": 1}}
        def purchase(sku, ts, result):
            return dict(buy(sku), ts=ts, observation=json.dumps({"ok": True, "result": result}))
        loss = {"ok": False, "error": "below_unit_floor"}
        unit = {"unit": "u-alt", "sku": "alt", "grade": "B", "cost": 600, "expires_at": 22000}
        received = {"ok": True, "quote": "q-alt", "tx_hash": "0xtest", "credits": 600, "units": [unit]}
        steps = [purchase("washed", 8450, loss), purchase("washed", 9700, loss),
                 purchase("washed", 9740, loss), purchase("alt", 10920, received)]
        prefs = loop.buy_history_preferences(steps, window)
        self.assertEqual(prefs["washed"], (2, False))  # two openings, not three quotes
        self.assertEqual(prefs["alt"], (0, True))
        self.assertEqual(loop.buy_history_preferences(steps, window + 1200).get("washed", (0, False)), (0, False))
        restocked = dict(received, quote="q-washed", tx_hash="0xwashed", units=[dict(unit, unit="u-washed", sku="washed")])
        reset = steps + [purchase("washed", 11000, restocked)]
        self.assertEqual(loop.buy_history_preferences(reset, window)["washed"], (0, True))
        incomplete = steps + [purchase("washed", 11000, dict(restocked, units=[{"sku": "washed"}]))]
        self.assertEqual(loop.buy_history_preferences(incomplete, window)["washed"], (2, False))
        busy = {"ok": False, "error": "quote_unavailable", "status": 429}
        self.assertEqual(loop.buy_history_preferences(steps + [purchase("washed", 11000, busy)], window), prefs)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir()
            (root / "ops").mkdir()
            clock = {"opens_at_ts": window, "closes_at_ts": window + 180, "at": window}
            (root / "ops/market_clock.json").write_text(json.dumps(clock))
            log = root / "logs/react.jsonl"
            log.write_text("\n".join(map(json.dumps, steps)))
            rows = [{"sku": sku, "target_held": 1, "held_now": 0, "price_caps": {"B": 12000},
                     "missed_buyers_24h": demand} for sku, demand in (("washed", 7), ("new", 2), ("alt", 2))]
            (root / "harness_check.json").write_text(json.dumps({"restock": rows}))
            picks = shim.window_candidates(root, clock, window + 5)
            self.assertEqual([json.loads(p.split("pay_guard ")[1])["sku"] for p in picks], ["alt", "new", "washed"])
            self.assertIn("alt", shim.restock_guard({}, buy("washed"), root, window + 5))
            self.assertIsNone(shim.restock_guard({}, buy("new"), root, window + 5))
            (root / "harness_check.json").write_text(json.dumps({"restock": rows[:1]}))
            self.assertIsNone(shim.restock_guard({}, buy("washed"), root, window + 5))
            (root / "harness_check.json").write_text(json.dumps({"restock": rows}))
            log.write_text("\n".join(map(json.dumps, steps + [purchase("alt", window + 10, busy)])))
            self.assertIsNone(shim.restock_guard({}, buy("washed"), root, window + 12))

    def test_proven_alternative_respects_buyer_variety_and_pack(self):
        names = {"washed": "씻어나온 쌀 5kg", "alt": "새청무 쌀 5kg", "bulk": "새청무 쌀 10kg"}
        sales = {"washed": 100, "alt": 50, "bulk": 200}
        prefs = {"washed": (2, False), "alt": (0, True), "bulk": (0, True)}
        for phrase, sku in (("쌀 5kg 주세요", "alt"), ("씻어나온 쌀 5kg 주세요", "washed")):
            with self.subTest(phrase=phrase):
                self.assertEqual(harness_check.restock_candidate("쌀", {"b": phrase}, names, sales,
                                                                 preferences=prefs)[2], sku)

    def test_margin_refusal_and_throttling_give_another_shortage_a_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir()
            (root / "ops").mkdir()
            clock = {"opens_at_ts": 1500, "closes_at_ts": 1680, "at": 1500}
            (root / "ops/market_clock.json").write_text(json.dumps(clock))
            rows = [{"sku": sku, "target_held": 1, "held_now": int(sku == "full"), "missed_buyers_24h": demand,
                     "price_caps": {"B": 1000}} for sku, demand in (("rice", 8), ("tea", 2), ("egg", 4), ("full", 9))]
            (root / "harness_check.json").write_text(json.dumps({"restock": rows}))
            def buy(sku):
                return {"action": "pay_guard", "args": {"mode": "buy", "sku": sku}}
            loss = dict(buy("rice"), ts=400, observation='{"ok":true,"result":{"ok":false,"error":"lot_margin"}}')
            busy = dict(buy("egg"), ts=1501, observation='{"ok":false,"status":429}')
            log = root / "logs/react.jsonl"
            log.write_text(json.dumps(loss))
            def order():
                return [json.loads(s.split("pay_guard ")[1])["sku"] for s in shim.window_candidates(root, clock, 1505)]
            self.assertEqual(order(), ["egg", "tea", "rice"])
            future = {"opens_at_ts": 2700, "closes_at_ts": 2880, "at": 2700}
            self.assertIn("rice", shim.window_candidates(root, future, 2705)[0])
            log.write_text("\n".join(map(json.dumps, [loss, busy])))
            self.assertEqual(order(), ["tea", "rice"])
            log.write_text("\n".join(map(json.dumps, [loss, busy, dict(loss, ts=1502)])))
            self.assertIn("tea", shim.restock_guard({}, buy("rice"), root, 1505))
            self.assertIsNotNone(shim.restock_guard({}, buy("full"), root, 1505))

    def test_announced_window_drives_wake_and_checks_before_and_after_model_latency(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            out = root / "ops/market_clock.json"
            schedule = {"now": 1000, "opens_at": 1020, "closes_at": 1200}
            with patch.object(market_clock, "OUT", out), patch.object(market_clock, "_get", return_value=schedule):
                clock = market_clock.pulse(now=1153)
            with patch.object(harness_check, "R", root):
                self.assertEqual(harness_check.customer_supply(1155), {"opens_at": 1173, "closes_at": 1353})
                self.assertEqual(harness_check.customer_supply(1174), {})
            self.assertEqual(market_clock.bend(300, now=1153, clock=clock)[0], 20)
            self.assertEqual(loop.supply_start(clock, 1173), 1173)
            self.assertIsNone(loop.supply_start(clock, 1353))
            row = {"sku": "rice", "target_held": 1, "held_now": 0, "price_caps": {"B": 12000}}
            (root / "harness_check.json").write_text(json.dumps({"restock": [row]}))
            buy = {"action": "pay_guard", "args": {"mode": "buy", "sku": "rice", "qty": 1}}
            scan = {"action": "market_call", "args": {"mode": "scan"}}
            incoming = {"messages": [{"role": "user", "content": "Messages waiting for you (answer with reply):"}]}
            self.assertIn("rice", shim.restock_guard({}, scan, root, 1174))
            self.assertIsNone(shim.restock_guard(incoming, scan, root, 1174))
            self.assertIsNone(shim.restock_guard({}, buy, root, 1174))
            self.assertIsNotNone(shim.restock_guard({}, buy, root, 1160))
            with patch.object(shim.time, "time", return_value=1170), patch.object(shim.time, "sleep") as pause:
                shim.await_imminent_opening(incoming, buy, root)
                shim.await_imminent_opening({}, scan, root)
                pause.assert_not_called()
                shim.await_imminent_opening({}, buy, root)
                pause.assert_called_once_with(3.05)
            clock.update(at=1340, open_now=True)
            out.write_text(json.dumps(clock))
            self.assertIsNotNone(shim.restock_guard({}, buy, root, 1354))
            (root / "logs").mkdir()
            failed = dict(buy, ts=1200, observation='{"ok":false,"error":"lot_margin"}')
            (root / "logs/react.jsonl").write_text(json.dumps(failed))
            clock["at"] = 1200
            out.write_text(json.dumps(clock))
            self.assertIsNotNone(shim.restock_guard({}, buy, root, 1201))
            self.assertIsNone(shim.restock_guard({}, scan, root, 1201))
            self.assertIsNone(shim.restock_guard({}, {"action": "pay_guard", "args": {"mode": "confirm"}}, root, 1354))

    def test_held_forge_reopens_without_hiding_other_work(self):
        cases = ["[S2 a2a_handler] A-28 재생 실패", "[S2 stock_and_price] P-1 가격 점검"]
        state = {}
        ready = loop.update_tasks(cases, state, 100, retry_at={"a2a_handler": 180})
        self.assertEqual([state[i]["text"] for i in ready], cases[1:])
        self.assertEqual(state[loop.task_id(cases[0])]["status"], "pending")
        ready = loop.update_tasks(cases, state, 181)
        self.assertIn(loop.task_id(cases[0]), ready)
        self.assertNotEqual(loop.task_id("[S3 card_writer] G-5 카드 가격 오류"),
                            loop.task_id("[S1 card_writer] forge 뒤 시나리오 G-5:replay 깨짐"))
        buy = "다음 공급창에 이 순서대로 pay_guard {mode:buy, sku:<SKU>}"
        rank = "[S3 card_writer] G-5 카드 가격 확인"
        ready = loop.update_tasks([buy, rank], state, 200, supply_opens_at=220)
        self.assertEqual([state[i]["text"] for i in ready], [rank])
        self.assertIn(loop.task_id(buy), loop.update_tasks([buy, rank], state, 211))

    def test_new_supply_resets_lot_failures_but_preserves_stock_verdict(self):
        args = {"mode": "buy", "sku": "egg"}
        def step(ts, err):
            return {"ts": ts, "action": "pay_guard", "args": args, "observation": json.dumps({"ok": False, "error": err})}
        before = [step(90, "lot_margin"), step(91, "restock_verdict")]
        sig = loop.signature("pay_guard", args)
        self.assertEqual(loop.counts(before, [], 101, 100)[0][sig], 1)
        throttles = [dict(step(101, "quote_unavailable"), observation='{"ok":false,"status":429}') for _ in range(4)]
        self.assertIn("egg", loop.tried_in_window(throttles[:1], 100)[0])
        self.assertIn("egg", loop.tried_in_window(throttles, 100)[0])
        self.assertNotIn("egg", loop.tried_in_window(throttles, 150)[0])
        self.assertFalse(loop.classify('{"ok":true,"price":429}')[2])

    def test_confirmation_does_not_consume_a_buy_attempt_or_allow_a_retry_on_uncertainty(self):
        confirm = {"ts": 115, "action": "pay_guard", "args": {"mode": "confirm", "quote": "older"}}
        unit = {"unit": "u-1", "sku": "egg", "grade": "B", "cost": 200, "expires_at": 800}
        receipt = {"ok": True, "quote": "older", "tx_hash": "tx-1", "credits": 200, "units": [unit]}
        completed = dict(confirm, observation=json.dumps({"ok": True, "result": receipt}))
        self.assertEqual(loop.window_buy_results([completed], 100), (set(), {}, set(), False))
        buy = {"ts": 110, "action": "pay_guard", "args": {"mode": "buy", "sku": "rice", "item": "rice", "qty": 2},
               "observation": '{"ok":true,"result":{"ok":false,"error":"below_unit_floor"}}'}
        self.assertEqual(loop.single_retry([buy, completed], 100), {"rice"})
        uncertain = dict(confirm, observation=json.dumps({"ok": True, "result": {
            "ok": False, "error": "confirm_uncertain", "quote": "older", "tx_hash": "tx-1"}}))
        self.assertEqual(loop.single_retry([buy, uncertain], 100), set())

    def test_supply_window_preserves_first_turn_and_skips_refused_stock(self):
        clock = {"starts_market": [800], "skew_s": 50, "at": 900, "open_now": True}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            rows = [{"sku": "G1", "held_now": 0, "target_held": 1, "median_b": 2000},
                    {"item": "G2", "held_now": 0, "target_held": 1, "price_caps": {"B": 2000}},
                    {"sku": "G3", "held_now": 0, "target_held": 1}]
            review = {"rank": 19, "status": "open", "observed_at": 890, "guidance": "순위 16→19"}
            (root / "harness_check.json").write_text(json.dumps({"restock": rows, "problems": ["card_writer 가격 확인"],
                                                                 "rank_review": review}))
            event = {"ts": 870, "action": "pay_guard", "args": {"sku": "G1", "mode": "buy"},
                     "observation": '{"ok": false, "error": "lot_margin"}'}
            (root / "logs/react.jsonl").write_text(json.dumps(event))
            body = {"messages": [{"role": "system", "content": "goal"}, {"role": "user", "content": "shop"}]}
            with patch.object(shim, "ROOT", root), patch.object(shim, "market_clock", return_value=(None, clock)), \
                    patch.object(shim.time, "time", return_value=900):
                noted = shim.clock_note(body)
                prepared = loop.prepare(noted, root, 900)
            self.assertEqual(len(prepared["messages"]), 2)
            self.assertIn("G2", prepared["messages"][0]["content"])
            self.assertNotIn("G1", prepared["messages"][0]["content"])
            self.assertNotIn("G3", prepared["messages"][0]["content"])
            self.assertIn(loop.HEADER, prepared["messages"][1]["content"])
            self.assertIn("순위 16→19", prepared["messages"][1]["content"])
            logged = json.loads((root / "logs/hermes-loop.jsonl").read_text().splitlines()[-1])
            self.assertEqual((logged["rank"], logged["rank_observed_at"]), (19, 890))
            self.assertEqual(body["messages"][0]["content"], "goal")

    def test_loss_review_selects_a_measurable_current_action(self):
        review = {"status": "open", "during": {"expired_cost": 4267, "sales_after_fees_and_cost": 39}}
        report = {"restock": [{"name": "요거트", "verdict": "매입 중지", "held_now": 3}]}
        self.assertIn("요거트", rank_review.action(review, report))
        report["excess_stock"] = [{"name": "그릭요거트", "held": 3, "target": 0}]
        self.assertIn("그릭요거트 3개(목표 0)", rank_review.action(review, report))
        self.assertEqual(rank_review.action({"status": "recovered"}, report), "")

    def test_block_history_counts_halts_separately_without_assigning_a_forge(self):
        old = [{"kind": "block", "action": "pay_guard", "ts": 800}] * 12
        rows = old + [{"kind": "halt", "ts": 1600}, {"kind": "block", "action": "read_tool", "ts": 1600}]
        with patch.object(scenario_check, "_jsonl", return_value=rows):
            result = scenario_check.i3_blocked_calls({"now": 1700})
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["metrics"]["blocked_10m"], {"read_tool": 1})
        self.assertEqual(result["metrics"]["halts_3h"], 1)

    def test_mixed_grade_lot_refusal_gets_one_qty_1_retry(self):
        # 12-07 10:06: eggs qty 3 and 총각김치 qty 2 were refused with below_unit_floor and never retried.
        bad = '{"ok": true, "result": {"ok": false, "error": "below_unit_floor"}}'
        steps = [{"ts": 105, "action": "pay_guard", "args": {"mode": "buy", "sku": "E", "qty": 3}, "observation": bad},
                 {"ts": 106, "action": "pay_guard", "args": {"mode": "buy", "sku": "K", "qty": 2}, "observation": bad},
                 {"ts": 107, "action": "pay_guard", "args": {"mode": "buy", "sku": "K", "qty": 1}, "observation": bad},
                 {"ts": 90, "action": "pay_guard", "args": {"mode": "buy", "sku": "R", "qty": 3}, "observation": bad}]
        self.assertEqual(loop.single_retry(steps, 100), {"E"})
        tried, _ = loop.tried_in_window(steps, 100)
        rows = [{"sku": "E", "name": "계란", "target_held": 3, "held_now": 0,
                 "price_caps": {"B": 1}, "estimated_single_margin": 1},
                {"sku": "K", "name": "김치", "target_held": 2, "held_now": 0, "price_caps": {"B": 1}}]
        out = shim.ranked_orders(rows, tried - {"E"}, {}, {}, {"E"})
        self.assertEqual([sku for sku, _ in out], ["E"])
        self.assertIn('"qty": 1', out[0][1])
        self.assertEqual(shim.buy_args(rows[0], "E")["qty"], 3)

    def test_refund_call_gets_the_verified_ledger_seqs(self):
        # 12-07 08:57: the agent sent the amount 8150 as settle_seq; ops/order_seqs.json has the real seqs.
        move = {"thought": "", "action": "warranty_refund", "args": {"mode": "refund", "order": "o-1", "settle_seq": 8150}}
        out = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            (root / "ops/order_seqs.json").write_text(json.dumps({"o-1": {"settle": 85106, "broken": 87095}}))
            with patch.object(shim, "ROOT", root):
                args = shim.move_of(shim.fill_refund_seqs(out))["args"]
                self.assertEqual((args["settle_seq"], args["broken_seq"]), (85106, 87095))
                other = json.dumps({"choices": [{"message": {"content": json.dumps(dict(move, args={"order": "o-2"}))}}]}).encode()
                self.assertEqual(shim.fill_refund_seqs(other), other)

    def test_limits_unit_cost_covers_the_dearest_restock_row(self):
        # 12-08 00:46: restock_unit_cost 402 -> max_pay_per_call 1,206 -> every rice/egg B buy refused.
        move = {"thought": "", "action": "memory", "args": {"mode": "limits", "restock_unit_cost": 402}}
        out = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "logs").mkdir()
            rows = [{"sku": "R", "price_caps": {"A": 12000, "B": 10600}}, {"sku": "E", "price_caps": {"C": 402}}]
            (root / "harness_check.json").write_text(json.dumps({"restock": rows}))
            with patch.object(shim, "ROOT", root):
                self.assertEqual(shim.move_of(shim.clamp_limits(out))["args"]["restock_unit_cost"], 10600)
                (root / "harness_check.json").write_text(json.dumps({"restock": rows[1:]}))
                self.assertEqual(shim.move_of(shim.clamp_limits(out))["args"]["restock_unit_cost"], 10000)
                (root / "harness_check.json").write_text(json.dumps({"restock": rows}))
                ok = json.dumps({"choices": [{"message": {"content": json.dumps(dict(move, args={"mode": "limits", "restock_unit_cost": 11000}))}}]}).encode()
                self.assertEqual(shim.clamp_limits(ok), ok)
                stop = json.dumps({"choices": [{"message": {"content": json.dumps(dict(move, args={"mode": "limits", "stop_reason": "x"}))}}]}).encode()
                self.assertEqual(shim.clamp_limits(stop), stop)

    def test_short_forge_of_a_regressed_tool_installs_the_snapshot(self):
        # 12-08 12:24-14:24: 40 'did not return the full file' sleeps on an S1 rollback; no buys for 2 h.
        move = {"thought": "", "action": "forge_tool", "args": {"name": "t", "logic": "x" * 10, "test": "y"}}
        out = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "logs").mkdir()
            snap = root / "ops/tool_snapshots/t/1208-111418"
            snap.mkdir(parents=True)
            (snap / "logic.py").write_text("L" * 1000)
            (snap / "test.py").write_text("T")
            (snap / "permission.yml").write_text("description: d\n")
            (root / "ops/scenario_check.json").write_text("[]")
            hit = [{"tool": "t", "snapshot": "ops/tool_snapshots/t/1208-111418", "broke": ["C-9:audit"]}]
            with patch.object(shim, "ROOT", root), patch("change_control.regressions", return_value=hit):
                args = shim.move_of(shim.guard_forge(out, "t", {"logic.py": "L" * 1000}))["args"]
                self.assertEqual((args["logic"], args["test"]), ("L" * 1000, "T"))
            with patch.object(shim, "ROOT", root), patch("change_control.regressions", return_value=[]):
                self.assertEqual(shim.move_of(shim.guard_forge(out, "t", {"logic.py": "L" * 1000}))["action"], "sleep")

    def test_card_writer_waits_after_a_forum_429(self):
        # 12-09 10:04-10:14: four card_writer 429s in 10 min.
        move = {"thought": "", "action": "card_writer", "args": {}}
        out = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "logs").mkdir()
            now = 1_800_000_000
            rows = [{"ts": now - 120, "action": "card_writer", "observation": "{\"error\": \"429 Too Many Requests\"}"}]
            (root / "logs/react.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            with patch.object(shim, "ROOT", root):
                self.assertEqual(shim.move_of(shim.forum_backoff(out, now))["action"], "sleep")
                self.assertEqual(shim.forum_backoff(out, now + 700), out)
                reply = json.dumps({"choices": [{"message": {"content": json.dumps(dict(move, action="forum_reply"))}}]}).encode()
                self.assertEqual(shim.forum_backoff(reply, now), reply)

    def test_card_writer_is_held_while_it_writes_string_skills(self):
        # 12-09 12:10: skills=['실재고 확인 ...'] -> a2a AgentCard parse fails for every SDK buyer.
        move = {"thought": "", "action": "card_writer", "args": {}}
        out = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "logs").mkdir()
            (root / "tools/card_writer").mkdir(parents=True)
            logic = root / "tools/card_writer/logic.py"
            logic.write_text("  skills=['실재고 확인','24시간 보증']\n")
            with patch.object(shim, "ROOT", root):
                self.assertEqual(shim.move_of(shim.forum_backoff(out, 1_800_000_000))["action"], "sleep")
                logic.write_text("  skills=[{'id':'ask','name':'말씀만 하세요','description':'x','tags':[]}]\n")
                self.assertEqual(shim.forum_backoff(out, 1_800_000_000), out)

    def test_an_idle_sleep_becomes_the_ad_when_the_forum_slot_is_open(self):
        # 12-09: leaders post every 5-6 min; we posted no ad 11:10-13:00. Replies and ads share one ~300 s slot.
        sleep = json.dumps({"choices": [{"message": {"content": json.dumps({"thought": "", "action": "sleep", "args": {"seconds": 60}})}}]}).encode()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "logs").mkdir()
            (root / "tools/card_writer").mkdir(parents=True)
            (root / "tools/card_writer/logic.py").write_text("  skills=[{'id':'a','name':'n','description':'d'}]\n")
            now = 1_800_000_000
            rows = [{"ts": now - 400, "action": "card_writer", "observation": "{\"forum\": \"posted\"}"},
                    {"ts": now - 100, "action": "forum_reply", "observation": "{\"ok\": false, \"error\": \"HTTP 429: {\\\"wait\\\":150.0}\"}"}]
            (root / "logs/react.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            with patch.object(shim, "ROOT", root):
                self.assertEqual(shim.forum_slot(now)[0], now - 100 + 155)
                self.assertEqual(shim.forum_backoff(sleep, now), sleep)                   # the 429 wait keeps the slot shut
                self.assertEqual(shim.move_of(shim.forum_backoff(sleep, now + 60))["action"], "card_writer")
                ad = json.dumps({"choices": [{"message": {"content": json.dumps({"thought": "", "action": "card_writer", "args": {}})}}]}).encode()
                self.assertEqual(shim.move_of(shim.forum_backoff(ad, now - 60))["action"], "sleep")

    def test_three_short_forges_pause_the_tool_tasks_for_an_hour(self):
        # 12-09 12:37-12:45: 7 short a2a_handler drafts in a row, none reached forge.jsonl.
        import hermes_loop
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "logs").mkdir()
            t = 1_800_000_000
            rows = [{"kind": "short_forge_blocked", "name": "a2a_handler", "ts": t - 300 + 60 * k} for k in range(3)]
            (root / "logs/hermes-loop.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            self.assertEqual(hermes_loop.short_forge_pauses(root, t), {"a2a_handler": t - 180 + 3600})
            self.assertEqual(hermes_loop.short_forge_pauses(root, t + 1800), {})
            state = {}
            probs = ["[S2 a2a_handler] A-33 재생 실패: 대안 규격", "[S2 stock_and_price] G-11 다시 forge"]
            open_ = hermes_loop.update_tasks(probs, state, t, retry_at=hermes_loop.short_forge_pauses(root, t))
            self.assertEqual([state[i]["text"][:20] for i in open_], [probs[1][:20]])

    def test_forum_reply_thread_goes_out_as_a_number(self):
        move = {"thought": "", "action": "forum_reply", "args": {"thread": "126502", "text": "안녕하세요"}}
        out = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        self.assertEqual(shim.move_of(shim.int_forum_thread(out))["args"]["thread"], 126502)
        bad = json.dumps({"choices": [{"message": {"content": json.dumps(dict(move, args={"thread": "김은주-0765", "text": "x"}))}}]}).encode()
        self.assertEqual(shim.int_forum_thread(bad), bad)

    def test_write_note_drops_section_header_lines(self):
        move = {"thought": "", "action": "write_note", "args": {"text": "NOW\n12-07 카드 갱신.\nFAILED\n12-07 환불 실패. 다음: refund"}}
        out = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        text = shim.move_of(shim.strip_note_heads(out))["args"]["text"]
        self.assertEqual(text, "12-07 카드 갱신.\n12-07 환불 실패. 다음: refund")
        one = json.dumps({"choices": [{"message": {"content": json.dumps(dict(move, args={"text": "FAILED 12-07 x. 다음: y"}))}}]}).encode()
        self.assertEqual(shim.strip_note_heads(one), one)

    def test_card_writer_waits_for_a_throttled_buyer_reply(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "logs").mkdir()
            busy = {"ts": 1000, "action": "forum_reply", "args": {"thread": 127192, "text": "x"},
                    "observation": '{"ok": true, "result": {"ok": false, "error": "HTTP 429: {\\"wait\\":161.7}"}}'}
            (root / "logs/react.jsonl").write_text(json.dumps(busy) + "\n")
            msg = shim.reply_pending(root, 1050)
            self.assertIn("127192", msg)
            self.assertIn("111초 뒤", msg)
            # 12-07 20:10: the ad no longer waits behind a reply (ads bring inquiries)
            self.assertIsNone(shim.restock_guard({}, {"action": "card_writer", "args": {}}, root, 1050))
            done = dict(busy, ts=1200, observation='{"ok": true, "result": {"ok": true, "data": {"post": 5}}}')
            (root / "logs/react.jsonl").write_text(json.dumps(busy) + "\n" + json.dumps(done) + "\n")
            self.assertIsNone(shim.reply_pending(root, 1250))

    def test_buy_qty_fits_the_per_call_pay_cap(self):
        row = {"target_held": 8, "held_now": 3, "price_caps": {"A": 18373, "B": 14686, "C": 1}}
        self.assertEqual(shim.buy_args(row, "rice", cap=30000)["qty"], 2)
        self.assertEqual(shim.buy_args(row, "rice", cap=10000)["qty"], 1)
        self.assertEqual(shim.buy_args(row, "rice")["qty"], 3)

    def test_one_forum_reply_per_thread(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "logs").mkdir()
            posted = {"ts": 1000, "action": "forum_reply", "args": {"thread": 128157, "text": "x"},
                      "observation": '{"ok": true, "result": {"ok": true, "data": {"post": 128259}}}'}
            (root / "logs/react.jsonl").write_text(json.dumps(posted) + "\n")
            again = {"action": "forum_reply", "args": {"thread": 128157, "text": "정정"}}
            self.assertIn("128157", shim.restock_guard({}, again, root, 1300))
            other = {"action": "forum_reply", "args": {"thread": 128999, "text": "y"}}
            self.assertIsNone(shim.restock_guard({}, other, root, 1300))
            self.assertIsNone(shim.restock_guard({}, again, root, 1000 + 21601))

    def test_card_writer_waits_30_min_unless_prices_changed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "logs").mkdir()
            card = {"ts": 1000, "action": "card_writer", "args": {},
                    "observation": '{"ok": true, "result": {"ok": true, "products": 17}}'}
            failed = dict(card, ts=900, observation='{"ok": true, "result": {"ok": false, "error": "429"}}')
            log = root / "logs/react.jsonl"
            log.write_text(json.dumps(failed) + "\n")
            self.assertIsNone(shim.card_fresh(root, 1100))
            log.write_text(json.dumps(failed) + "\n" + json.dumps(card) + "\n")
            self.assertIn("200초 뒤", shim.card_fresh(root, 1100))
            self.assertIsNotNone(shim.restock_guard({}, {"action": "card_writer", "args": {}}, root, 1100))
            self.assertIsNone(shim.card_fresh(root, 1301))
            price = {"ts": 1050, "action": "stock_and_price", "args": {},
                     "observation": '{"ok": true, "result": {"ok": true, "lines": 17}}'}
            log.write_text(json.dumps(card) + "\n" + json.dumps(price) + "\n")
            self.assertIsNone(shim.card_fresh(root, 1100))

    def test_refund_waits_until_the_tool_checksums_the_address(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "tools/warranty_refund").mkdir(parents=True)
            (root / "tools/warranty_refund/logic.py").write_text("k.pay(buyer, wei)")
            move = {"action": "warranty_refund", "args": {"mode": "refund", "order": "o-1"}}
            self.assertIn("체크섬", shim.restock_guard({}, move, root, 1000))
            (root / "tools/warranty_refund/logic.py").write_text("k.pay(to_checksum_address(buyer), wei)")
            self.assertIsNone(shim.restock_guard({}, move, root, 1000))

    def test_fresh_staple_with_market_volume_gets_the_buy_uplift(self):
        egg = {"staple": True, "name": "한계란 20구", "market_settles_24h": 162}
        self.assertTrue(harness_check.uplift_ok(egg))
        self.assertFalse(harness_check.uplift_ok(dict(egg, market_settles_24h=20)))
        self.assertFalse(harness_check.uplift_ok(dict(egg, our_expired_24h=1)))
        self.assertTrue(harness_check.uplift_ok({"staple": True, "name": "쌀 5kg"}))


if __name__ == "__main__":
    unittest.main()
