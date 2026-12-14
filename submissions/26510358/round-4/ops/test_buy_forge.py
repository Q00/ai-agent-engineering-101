"""Exercise model transport and the agent's own repair proposals without calling a service."""
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import llm_shim
import scenario_check
import shelf_probe


def supply_receipt(sku):
    units = [{"unit": uid, "sku": sku, "grade": "B", "cost": 800, "expires_at": 99000}
             for uid in ("u-first", "u-second")]
    return {"ok": True, "quote": "q-example", "tx_hash": "tx-example", "credits": 1600, "units": units}


class BuyTransportTest(unittest.TestCase):
    buy = {"action": "pay_guard", "args": {"mode": "buy", "sku": "egg", "qty": 2}}

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / "ops").mkdir()
        (self.root / "logs").mkdir()
        self.clock = self.root / "ops/market_clock.json"
        self.clock.write_text(json.dumps({"at": 1000, "opens_at_ts": 1000, "closes_at_ts": 1180}))
        self.log = self.root / "logs/react.jsonl"
        self.enterContext(patch.object(llm_shim, "ROOT", self.root))
        self.enterContext(patch.object(llm_shim, "REACT_ONLY", True))
        self.enterContext(patch.object(llm_shim, "over_budget", return_value=False))
        self.enterContext(patch("urllib.request.urlopen", side_effect=AssertionError("network")))

    def previous(self, ts=1030, sku="rice", **result):
        return dict(self.buy, ts=ts, args=dict(self.buy["args"], sku=sku),
                    observation=json.dumps({"ok": True, "result": result}))

    def deliver(self, *history, move=None, now=1035, latency=0, backend="openai", messages=(), status=200):
        self.log.write_text("\n".join(map(json.dumps, history)))
        sent = json.dumps({"model": "test", "messages": messages}).encode()
        answer = json.dumps({"choices": [{"message": {"content": json.dumps(move or self.buy)}}]}).encode()
        handler = object.__new__(llm_shim.Handler)
        handler.path = "/v1/chat/completions"
        handler.headers = {"content-length": str(len(sent))}
        handler.rfile, handler.wfile = io.BytesIO(sent), io.BytesIO()
        handler.send_response = handler.send_header = handler.end_headers = handler.log_usage = lambda *args: None
        handler.keepalive = threading.Event
        handler._wlock = threading.Lock()
        waits = []
        def wait(seconds):
            self.assertFalse(handler._wlock.locked())
            self.assertEqual(handler.wfile.getvalue(), b"")
            waits.append(seconds)
        def complete(*args):
            clock.now = now
            return (status, answer, {}) if backend == "claude" else (status, answer)
        clock = SimpleNamespace(now=now - latency, sleep=wait)
        clock.time = clock.monotonic = lambda: clock.now
        with (patch.dict("os.environ", SHIM_BACKEND=backend),
              patch.object(llm_shim, "time", clock),
              patch.object(llm_shim, "claude_complete", side_effect=complete) as claude,
              patch.object(llm_shim, "upstream_post", side_effect=complete) as upstream):
            handler.do_POST()
        self.assertEqual(claude.call_count + upstream.call_count, 1)
        self.assertEqual(handler.wfile.getvalue(), answer)
        return waits

    def test_both_backends_delay_the_chosen_buy_once_across_skus(self):
        for backend in ("openai", "claude"):
            with self.subTest(backend=backend):
                refused = self.previous(ok=False, error="below_unit_floor")
                scan = {"ts": 1034, "action": "status", "args": {}}
                self.assertEqual(self.deliver(refused, scan, backend=backend), [6])
                same = self.previous(sku="egg", **supply_receipt("egg"))
                self.assertEqual(self.deliver(same, now=1040.75, backend=backend), [0.25])
                self.assertEqual(self.deliver(same, now=1041, backend=backend), [])

    def test_uncertain_result_never_generates_another_request(self):
        uncertain = self.previous(ok=False, error="confirm_uncertain")
        self.assertEqual(self.deliver(uncertain), [6])
        for move in ({"action": "status"}, {"action": "reply"}, {"action": "market_call", "args": {"mode": "scan"}},
                     {"action": "pay_guard", "args": ["buy"]}):
            self.assertEqual(self.deliver(uncertain, move=move), [])
        self.assertEqual(self.deliver(uncertain, status=429), [])

    def test_confirmation_passes_immediately_and_does_not_start_a_quote_interval(self):
        confirm = {"action": "pay_guard", "args": {"mode": "confirm", "quote": "q-example"}}
        completed = dict(confirm, ts=1034, observation=json.dumps({"ok": True, "result": supply_receipt("egg")}))
        recent_buy = self.previous(error="below_unit_floor", ok=False)
        for backend in ("openai", "claude"):
            self.assertEqual(self.deliver(recent_buy, move=confirm, backend=backend), [])
            self.assertEqual(self.deliver(completed, backend=backend), [])
            self.assertEqual(self.deliver(recent_buy, completed, backend=backend), [6])

    def test_late_rice_to_egg_switch_only_waits_when_five_seconds_will_remain(self):
        # 17:10:35 rice refused, 17:10:41 egg requested, 17:10:51 host close.
        rice = self.previous(1164, ok=False, error="below_unit_floor")
        self.assertEqual(self.deliver(rice, now=1170), [5])
        self.assertEqual(self.deliver(self.previous(1165), now=1171), [])
        self.assertEqual(self.deliver(self.previous(1178), now=1180), [])

    def test_only_a_fresh_local_opening_and_valid_timestamps_can_delay_transport(self):
        self.assertEqual(self.deliver(self.previous(1040), self.previous("bad")), [])
        self.assertEqual(self.deliver(self.previous(1030), self.previous(1040), self.previous("bad")), [6])
        self.clock.write_text(json.dumps({"at": 990, "opens_at_ts": 1000, "closes_at_ts": 1180, "open_now": False}))
        self.assertEqual(self.deliver(now=997), [4])
        self.assertEqual(self.deliver(self.previous(996), now=997), [10])
        self.assertEqual(self.deliver(self.previous(1000), now=1005), [6])
        self.assertEqual(self.deliver(now=970), [])
        for stale in ({}, [], {"at": 1036}, {"at": 854}, {"at": None}, {"closes_at_ts": "1180"},
                      {"opens_at_ts": 1180}, {"opens_at_ts": 900}, {"opens_at_ts": 1251, "closes_at_ts": 1431}):
            with self.subTest(clock=stale):
                if stale:
                    stale = {"at": 1000, "opens_at_ts": 1000, "closes_at_ts": 1180, **stale}
                self.clock.write_text(json.dumps(stale))
                self.assertEqual(self.deliver(self.previous()), [])

    def test_pending_messages_and_model_deadlines_take_priority(self):
        pending = {"role": "user", "content": 'New messages waiting for you (answer with reply):\n[{"id":"m1"}]'}
        self.assertEqual(self.deliver(self.previous(), messages=[pending]), [])
        answered = [pending, {"role": "assistant", "content": '{"action":"reply","args":{"to":"m1"}}'},
                    {"role": "user", "content": "Observation: sent"}]
        self.assertEqual(self.deliver(self.previous(), messages=answered), [6])
        self.assertEqual(self.deliver(self.previous(), backend="claude", latency=55), [])
        self.assertEqual(self.deliver(self.previous(), latency=175), [])


class LegacyBuySuggestionTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(llm_shim, "ROOT", self.root))
        (self.root / "logs").mkdir()
        (self.root / "ops").mkdir()
        self.clock = {"at": 1000, "opens_at_ts": 1000, "closes_at_ts": 1180, "open_now": True}
        (self.root / "ops/market_clock.json").write_text(json.dumps(self.clock))
        self.row = {"sku": "egg", "held_now": 0, "target_held": 2, "price_caps": {"B": 1000}}
        self.order = {"action": "pay_guard", "args": {"mode": "buy", "sku": "egg", "item": "egg", "qty": 2}}
        self.refusal = {"ok": False, "error": "below_unit_floor"}

    def suggest(self, rows, *history):
        (self.root / "harness_check.json").write_text(json.dumps({"restock": rows}))
        (self.root / "logs/react.jsonl").write_text("\n".join(map(json.dumps, history)))
        candidates = llm_shim.window_candidates(self.root, self.clock, 1100)
        return [(order["sku"], order["qty"]) for order in
                (json.loads(c.split("pay_guard ")[1]) for c in candidates)]

    def attempt(self, result, qty=2, **wrapper):
        return dict(self.order, ts=1050, args=dict(self.order["args"], qty=qty),
                    observation=json.dumps({"ok": True, "result": result, **wrapper}))

    def test_cap_reduction_preserves_legacy_initial_orders_but_skips_known_losing_singles(self):
        loss = dict(self.row, estimated_single_margin=-1)
        self.assertEqual(self.suggest([loss]), [("egg", 2)])
        (self.root / "agent_limits.json").write_text(json.dumps({"max_pay_per_call": 1500}))
        self.assertEqual(self.suggest([self.row]), [("egg", 1)])
        self.assertEqual(self.suggest([dict(self.row, estimated_single_margin=1)]), [("egg", 1)])
        for margin in (-1, 0, None, True, "unknown"):
            with self.subTest(margin=margin):
                self.assertEqual(self.suggest([dict(self.row, estimated_single_margin=margin)]), [])

    def test_single_retry_requires_profit_and_an_unambiguous_pre_payment_refusal(self):
        profitable = dict(self.row, estimated_single_margin=1)
        for qty in (2, 3):
            self.assertEqual(self.suggest([profitable], self.attempt(self.refusal, qty)), [("egg", 1)])
        for row in (self.row, dict(self.row, estimated_single_margin=0), dict(self.row, estimated_single_margin=-1)):
            with self.subTest(row=row):
                self.assertEqual(self.suggest([row], self.attempt(self.refusal)), [])
        for qty in (1, 4, None, "2", 2.0):
            with self.subTest(qty=qty):
                self.assertEqual(self.suggest([profitable], self.attempt(self.refusal, qty)), [])
        for field in ("tx_hash", "quote", "units", "credits", "state", "status"):
            with self.subTest(field=field):
                evidence = {field: 429 if field == "status" else "present"}
                self.assertEqual(self.suggest([profitable], self.attempt(dict(self.refusal, **evidence))), [])
                self.assertEqual(self.suggest([profitable], self.attempt(self.refusal, **evidence)), [])
        for invalid in ({"error": "below_unit_floor"}, {"ok": True, "error": "below_unit_floor"},
                        {"ok": False, "error": "other", "detail": "below_unit_floor"}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.suggest([profitable], self.attempt(invalid)), [])

    def test_a_second_attempt_or_uncertainty_never_revives_an_earlier_refusal(self):
        rows = [dict(self.row, estimated_single_margin=1)]
        refused = self.attempt(self.refusal)
        for event in (refused, self.attempt(supply_receipt("egg")),
                      self.attempt({"ok": False, "error": "payment_uncertain"}),
                      self.attempt({"ok": False, "error": "quote_unavailable", "status": 429}),
                      dict(refused, observation="truncated")):
            with self.subTest(observation=event["observation"]):
                self.assertEqual(self.suggest(rows, refused, event), [])
                self.assertEqual(self.suggest(rows, event, refused), [])
        uncertain = self.attempt({"ok": False, "error": "confirm_uncertain"})
        self.assertEqual(self.suggest(rows + [dict(self.row, sku="rice")], uncertain), [])

    def test_throttle_defers_sku_to_next_opening_and_guard_does_not_repeat_the_lot(self):
        rows = [dict(self.row, estimated_single_margin=1)]
        busy = self.attempt({"ok": False, "error": "quote_unavailable", "status": 429})
        self.assertEqual(self.suggest(rows, busy), [])
        self.assertIn("429", llm_shim.restock_guard({}, self.order, self.root, 1100))
        self.assertEqual(self.suggest(rows, dict(busy, ts=900)), [("egg", 2)])
        self.assertEqual(self.suggest(rows, self.attempt(self.refusal)), [("egg", 1)])
        self.assertIsNotNone(llm_shim.restock_guard({}, self.order, self.root, 1100))
        single = dict(self.order, args=dict(self.order["args"], qty=1))
        self.assertIsNone(llm_shim.restock_guard({}, single, self.root, 1100))

    def test_tool_failure_after_transfer_suspends_all_suggestions_in_the_window(self):
        rows = [dict(self.row, estimated_single_margin=1), dict(self.row, sku="rice")]
        confirmed = supply_receipt("egg")
        self.assertEqual(self.suggest(rows, self.attempt(confirmed)), [("rice", 2)])
        previous = self.attempt(self.refusal)
        for envelope in ({"ok": False, "error": "tool failed", "payments_sent": ["transfer"]},
                         {"ok": False, "result": self.refusal}, {"result": self.refusal},
                         {"ok": True, "payments_sent": ["transfer"], "result": self.refusal},
                         {"ok": True, "result": dict(self.refusal, payments_sent=["transfer"])},
                         {"ok": True, "result": dict(self.refusal, tx_hash="maybe")},
                         {"ok": True, "result": {"ok": False, "error": "confirm_not_verified", "status": 429}},
                         {"ok": True, "result": {"ok": True, "tx_hash": "not-verified"}},
                         {"ok": True, "result": dict(confirmed, tx_hash=True)},
                         {"ok": True, "result": {"ok": False, "error": "timeout"}},
                         {"ok": False, "error": "timed out"}):
            with self.subTest(envelope=envelope):
                self.assertEqual(self.suggest(rows, dict(previous, observation=json.dumps(envelope))), [])

    def test_incomplete_or_pending_receipt_cannot_release_another_order(self):
        rows = [self.row, dict(self.row, sku="rice")]
        receipt = supply_receipt("egg")
        first, second = receipt["units"]
        for changes in ({"units": [first]}, {"units": [first, first]}, {"units": [first, {"sku": "egg"}]},
                        {"units": [first, dict(second, sku="rice")]}, {"state": "pending"}, {"quote": ""},
                        {"credits": None}, {"credits": True}):
            with self.subTest(changes=changes):
                self.assertEqual(self.suggest(rows, self.attempt(dict(receipt, **changes))), [])

    def test_confirming_an_older_transfer_requires_a_matching_verified_quote(self):
        confirm = {"action": "pay_guard", "args": {"mode": "confirm", "quote": "q-example"}, "ts": 1099}
        receipt = supply_receipt("egg")
        completed = dict(confirm, observation=json.dumps({"ok": True, "result": receipt}))
        self.assertEqual(self.suggest([self.row], completed), [("egg", 2)])
        for result in ({"ok": False, "error": "confirm_uncertain", "quote": "q-example", "tx_hash": "tx-example"},
                       {"ok": False, "error": "confirm_not_verified", "quote": "q-example",
                        "tx_hash": "tx-example", "status": 429},
                       dict(receipt, quote="different"), dict(receipt, state="pending"), dict(receipt, units=[])):
            with self.subTest(result=result):
                event = dict(confirm, observation=json.dumps({"ok": True, "result": result}))
                self.assertEqual(self.suggest([self.row], event), [])
                self.assertEqual(self.suggest([self.row], dict(event, ts=990)), [("egg", 2)])


class SelectedBuyForgeTest(unittest.TestCase):
    def test_margin_diagnostics_preserve_existing_payment_checks(self):
        original = ("def decide():\n if repeated: return fail('duplicate_transfer')\n"
                    " if receive < cost: return fail('below_unit_floor')\n if net < n + fee: return fail('lot_margin')\n")
        data = ", margin={'expected_net': net, 'goods_cost': goods, 'storage': storage, 'network_fee': fee, 'shortfall': n+fee-net, 'grades': GRADES}"
        candidate = original.replace("'below_unit_floor')", "'below_unit_floor'" + data.replace("GRADES", "[u['grade']]") + ")")
        candidate = candidate.replace("'lot_margin')", "'lot_margin'" + data.replace("GRADES", "[unit['grade'] for unit in us]") + ")")
        baseline_test = "def test(run,k):\n assert run('duplicate')['error'] == 'duplicate_transfer'"
        files = {"logic.py": original, "test.py": baseline_test, "permission.yml": "permission:\n  wallet: [pay]\n"}
        def guarded(source, **changes):
            move = {"action": "forge_tool", "args": {"name": "pay_guard", "logic": source,
                    "test": baseline_test + "\n assert check_evidence()", "permission": {"wallet": ["pay"]}, **changes}}
            out = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
            with patch.object(llm_shim, "margin_repair_pending", return_value=True):
                return llm_shim.move_action(llm_shim.guard_forge(out, "pay_guard", files))
        with patch("quote_scenarios.check_file", return_value={"below_unit_floor": True, "lot_margin": True}) as replay:
            self.assertEqual(guarded(candidate), "forge_tool")
            self.assertEqual(replay.call_count, 1)
            self.assertEqual(guarded(candidate.replace("if repeated", "if False")), "sleep")
            self.assertEqual(guarded(candidate.replace("for unit in us]", "for unit in us if change_quote()]")), "sleep")
            self.assertEqual(guarded(candidate, test="def test(run,k): pass"), "sleep")
            self.assertEqual(guarded(candidate, permission={"wallet": ["sign", "pay"]}), "sleep")
            self.assertEqual(guarded(original), "sleep")
            self.assertEqual(replay.call_count, 1)
        with patch("quote_scenarios.check_file", return_value={"mixed_lot_margin": False}):
            self.assertEqual(guarded(candidate), "sleep")
        # 12-10 E-13 v2: restoring missing lot_margin (with int(...) casts & net < goods + fee) passes guard_forge.
        v22_missing_lot = ("def decide():\n if repeated: return fail('duplicate_transfer')\n"
                           " if receive < cost: return fail('below_unit_floor', margin={'expected_net': int(receive), 'goods_cost': int(cost), 'storage': int(storage), 'network_fee': int(fee), 'shortfall': int(cost-receive), 'grades': [u['grade']]})\n")
        v23_restored = (v22_missing_lot
                        + " if net < goods + fee: return fail('lot_margin', margin={'expected_net': int(net), 'goods_cost': int(goods), 'storage': int(storage), 'network_fee': int(fee), 'shortfall': int(goods+fee-net), 'grades': [unit['grade'] for unit in us]})\n")
        files_v22 = dict(files, **{"logic.py": v22_missing_lot})
        move_v23 = {"action": "forge_tool", "args": {"name": "pay_guard", "logic": v23_restored,
                    "test": baseline_test + "\n assert check_sunk()", "permission": {"wallet": ["pay"]}}}
        out_v23 = json.dumps({"choices": [{"message": {"content": json.dumps(move_v23)}}]}).encode()
        with patch.object(llm_shim, "margin_repair_pending", return_value=True), \
             patch("quote_scenarios.check_file", return_value={"below_unit_floor": True, "lot_margin": True, "sunk_storage_allowed": True}):
            self.assertEqual(llm_shim.move_action(llm_shim.guard_forge(out_v23, "pay_guard", files_v22)), "forge_tool")

    def test_raw_python_is_presented_and_a_near_match_never_edits_it(self):
        files = {"logic.py": 'def pick():\n    return r"\\d{2}\\s?"\n', "test.py": "def test(): pass\n"}
        wrong = r'    return r"\\d{2}\\s?"'
        edits = {"logic.py": [{"old": "def pick():", "new": "def select():"}, {"old": wrong, "new": "broken"}]}
        def proposal(patches):
            move = {"action": "forge_tool", "args": {"name": "a2a_handler", "edits": patches}}
            return json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir()
            with patch.object(llm_shim, "ROOT", root):
                before = llm_shim.forge_source_context("a2a_handler", files)
                self.assertIn("--- BEGIN CURRENT FILE logic.py ---\n" + files["logic.py"], before)
                self.assertNotIn(wrong, before)
                fail = llm_shim.expand_edits(proposal(edits), "a2a_handler", files)
                self.assertEqual(llm_shim.move_action(fail), "sleep")
                self.assertIn("intermediate draft", llm_shim.move_of(fail)["thought"])
                after = llm_shim.forge_source_context("a2a_handler", files)
                self.assertIn("logic.py #2, 0 exact matches", after)
                self.assertIn(wrong, after)
                self.assertIn("L2\n" + files["logic.py"].splitlines()[1], after)
                self.assertIn("rejected intermediate draft", after)
                self.assertNotIn("Previous candidate", llm_shim.forge_source_context("other_tool", files))
                correct = {"logic.py": [{"old": files["logic.py"].splitlines()[1], "new": "    return 2"}]}
                fixed = llm_shim.expand_edits(proposal(correct), "a2a_handler", files)
                self.assertEqual(llm_shim.move_of(fixed)["args"]["logic"], "def pick():\n    return 2\n")

    def test_s1_prompt_focuses_on_explicit_purchase_and_preserves_prior_reissue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "ops/task_list.json").write_text(json.dumps({"items": {
                "x": {"status": "in_progress", "text": "[S1 a2a_handler] B-19 재현"}}}))
            rows = [{"id": sid, "kind": "conversation", "status": "fail", "sev": 3} for sid in ("A-28", "B-8", "B-19")]
            rows[2].update(sev=1, metrics={"payable_selected_units": 0})
            (root / "ops/scenario_check.json").write_text(json.dumps({"results": rows}))
            with patch.object(llm_shim, "ROOT", root):
                ctx = llm_shim.customer_repair_context("a2a_handler", {"logic.py": " reissue=bool(previous)"})
            self.assertIn("Fix B-19 first", ctx)
            self.assertIn("B-19 inventory", ctx)
            for sid in ("A-29", "A-30", "A-31"):
                self.assertRegex(ctx, f"Related current-turn control {sid}: .*?→ checkouts 0")
            self.assertIn("F-2 and A-26", ctx)
            self.assertIn(" reissue=bool(previous)", ctx)
            self.assertNotIn("A-28 inventory", ctx)
            self.assertNotIn("최종 총액 9300", ctx)

    def test_target_requires_a_pass_only_for_a_reproduced_sale_block(self):
        blocked = ("fail", "buy has no signed egg", {"payable_selected_units": 0})
        other_failure = ("fail", "first quote omits rice")
        passed = ("pass", "one signed egg")
        for required, live, candidate, reject in [
            (True, blocked, blocked, True), (True, blocked, other_failure, True),
            (True, blocked, passed, False), (False, blocked, blocked, False),
            (True, other_failure, other_failure, False),
        ]:
            with (self.subTest(required=required, live=live[1], candidate=candidate[1]),
                  patch("importlib.reload", side_effect=lambda module: module),
                  patch.object(shelf_probe, "run", return_value={"ok": [], "fail": []}),
                  patch.object(scenario_check, "h1_loss_reservations", return_value={}),
                  patch.object(scenario_check, "replay", side_effect=[{"B-19": live}, {"B-19": candidate}])):
                errors = shelf_probe.regressions("candidate", require_selected_buy=required)
                self.assertEqual(bool(errors), reject)
                if reject:
                    self.assertIn(candidate[1], errors[0])

    def test_guard_returns_the_rejected_candidate_evidence_to_the_next_forge(self):
        move = {"action": "forge_tool", "args": {"name": "a2a_handler", "logic": "candidate"}}
        response = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        failure = "B-19 구매 선택 미해결: buyer received rice after choosing an egg"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            (root / "ops/scenario_check.json").write_text(json.dumps({
                "results": [{"id": "B-19", "status": "fail", "kind": "conversation"}]}))
            for title, required in [("[S1 a2a_handler] B-19 결제서 누락", True), ("[S2 a2a_handler] A-28", False)]:
                (root / "ops/task_list.json").write_text(json.dumps({
                    "items": {"task": {"status": "in_progress", "text": title}}}))
                with (patch.object(llm_shim, "ROOT", root),
                      patch.object(shelf_probe, "regressions", return_value=[failure] if required else []) as probe):
                    out = llm_shim.guard_forge(response, "a2a_handler", {"logic.py": "old"})
                    probe.assert_called_once_with("candidate", require_selected_buy=required, require_followups=False)
                    self.assertEqual(llm_shim.move_action(out), "sleep" if required else "forge_tool")
                    if required:
                        self.assertIn(failure, llm_shim.customer_repair_context("a2a_handler"))
                    probe.reset_mock()
                    self.assertEqual(llm_shim.guard_forge(response, "card_writer", {"logic.py": "old"}), response)
                    probe.assert_not_called()

    def test_followup_repair_requires_all_three_only_on_its_ordinary_s2_task(self):
        ids = ("A-29", "A-30", "A-31")
        passed = ("pass", "accurate reply")
        failed = ("fail", "wrong item quoted")
        live = dict.fromkeys(ids, failed)
        live["B-19"] = passed
        for required, missing, expected in [
            (True, ["A-29", "A-30", "A-31"], 3), (True, ["A-30"], 1),
            (True, [], 0), (False, ["A-29", "A-30", "A-31"], 0),
        ]:
            candidate = dict.fromkeys(live, passed)
            candidate.update(dict.fromkeys(missing, failed))
            with (self.subTest(required=required, missing=missing),
                  patch("importlib.reload", side_effect=lambda module: module),
                  patch.object(shelf_probe, "run", return_value={"ok": [], "fail": []}),
                  patch.object(scenario_check, "h1_loss_reservations", return_value={}),
                  patch.object(scenario_check, "replay", side_effect=[live, candidate])):
                errors = shelf_probe.regressions("candidate", require_followups=required)
                self.assertEqual(len(errors), expected)
                for sid in missing if required else []:
                    self.assertTrue(any(sid in e and "wrong item quoted" in e for e in errors))

    def test_s2_followup_task_priority_prompt_and_candidate_feedback(self):
        def result(sid, status, severity):
            return {"id": sid, "status": status, "kind": "conversation", "tool": "a2a_handler", "sev": severity,
                    "problem": status == "fail", "action": "재생 실패", "src": "손님 로그", "detail": "두번째 답장"}
        rows = [result(sid, "fail", severity) for sid, severity in (("A-28", 2), ("A-31", 2), ("A-29", 3), ("A-30", 3))]
        rows.append(result("B-19", "pass", 3))
        title = scenario_check.problems(rows)[0]
        self.assertTrue(title.startswith("[S2 a2a_handler] A-31 "))
        self.assertIn("A-29·A-30·A-31", title[:110])
        self.assertTrue(scenario_check.problems(rows + [result("H-1", "fail", 1)])[0].startswith("[S1 a2a_handler] H-1 "))
        self.assertTrue(scenario_check.problems(rows[:-1])[0].startswith("[S2 a2a_handler] A-28 "))
        move = {"action": "forge_tool", "args": {"name": "a2a_handler", "logic": "candidate"}}
        response = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        misses = ["A-29 후속 문의 미해결: 생선만 안내", "A-30 후속 문의 미해결: 취나물 발행"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            (root / "ops/scenario_check.json").write_text(json.dumps({"results": rows}))
            (root / "ops/task_list.json").write_text(json.dumps({"items": {"x": {"status": "in_progress", "text": title}}}))
            with (patch.object(llm_shim, "ROOT", root), patch.object(shelf_probe, "regressions", return_value=misses) as probe):
                out = llm_shim.guard_forge(response, "a2a_handler", {"logic.py": "old"})
                probe.assert_called_once_with("candidate", require_selected_buy=False, require_followups=True)
                self.assertEqual(llm_shim.move_action(out), "sleep")
                prompt = llm_shim.customer_repair_context("a2a_handler")
                for fact in ("A-29", "A-30", "A-31", "A-32", "F-2/A-26", "B-18/B-19", *misses):
                    self.assertIn(fact, prompt)
                self.assertNotIn("A-28 inventory", prompt)
