"""Owner review, advice and guarded replay use only synthetic supply records."""
import hashlib
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import harness_check as harness
import llm_shim as shim
import scenario_check as scenarios


ROOT = Path(__file__).resolve().parents[1]
REQUEST = "tmp/hermes-pending-review-1212.json"
RELEASE = "tmp/hermes-reviewed-buy-1212.json"
RICE, MILK, SOY = "G00000123", "G00000456", "G53c53244"


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class IncidentFixture(unittest.TestCase):
    now = 1797068000

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT / "tmp")))
        for folder in ("ops", "tmp", "logs"):
            (self.root / folder).mkdir()
        self.enterContext(patch.object(harness, "R", self.root))
        quote = "offline-incident"
        self.pending = dict(ts=1797066365.399955, quote=quote, sku=SOY, credits=4208, qty=1,
                            to="0x" + "a" * 40, state="pending",
                            data_hex="0x" + hashlib.sha256(quote.encode()).hexdigest())
        self.review = dict(row_sha256=digest(self.pending), verified_at=self.now - 5, chain_id=450815,
                           chain_through=25638495, ledger_through=153236, soy_stock=0,
                           no_matching_transfer=True, no_matching_supply=True)
        self.release = dict(row_sha256=digest(self.pending), allowed_skus=[RICE, MILK])
        self.put("pay_log.json", [self.pending])
        self.owner = dict(max_pay_per_call=100000, max_pay_per_day=5000000, max_loss_per_day=30000,
                          min_balance=3500000, round_end_estimate="2026-12-14 23:59")
        self.operating = dict(max_pay_per_call=45000, max_pay_per_day=5000000, max_loss_per_day=5397,
                              set_at="2026-12-12 18:33")
        self.put("owner_limits.json", self.owner)

    def put(self, name, value):
        (self.root / name).write_text(json.dumps(value))

    def current_goal(self):
        self.put("ops/goal_patches.json", [])
        goal = json.loads((ROOT / "agent.json").read_text())["goal"]
        self.put("agent.json", {"goal": goal})
        self.start = "Market: fixture\n\nYour goal: "
        self.current = self.start + goal + "\n\nYour personality: fixture"
        logic = self.root / "tools/pay_guard/logic.py"
        logic.parent.mkdir(parents=True)
        logic.symlink_to(ROOT / "tools/pay_guard/logic.py")

    def measure_document(self):
        active = [s for s in scenarios.CHECKS if s[0] == "E-16"]
        with (patch.object(scenarios, "R", self.root), patch.object(scenarios, "CHECKS", active),
              patch.object(scenarios, "replay_checks", return_value=[])):
            rows = scenarios.run_all(now=self.now, report={"hours_to_close": 30})
            scenarios.write([row for row in rows if row["id"] == "E-16"], self.now)
        return json.loads((self.root / "ops/scenario_check.json").read_text())


class OwnerPreview(IncidentFixture):
    def setUp(self):
        super().setUp()
        self.put("ops/market_clock.json", dict(at=self.now, opens_at_ts=self.now - 5, closes_at_ts=self.now + 130,
                                               period_s=1200, next_open="fixture", next_open_ts=self.now + 1195))
        self.rows = [dict(sku=sku, name=name, category="우유/두유", item=sku, target_held=1, held_now=0,
                          price_caps={"B": 1700}, verdict="매입", estimated_order_qty=1,
                          estimated_lot_margin=200, estimated_single_margin=200)
                     for sku, name in ((RICE, "쌀"), (MILK, "일반 흰우유"), (SOY, "생수"), ("G00000789", "쌀"))]

    def preview(self, *, short=False):
        report = {"at": time.strftime("%F %H:%M", time.localtime(self.now)), "restock": self.rows,
                  "hours_to_close": 30, "problems": ["공급창 매입 후보 · stale", "고객 응대"]}
        previous = json.dumps(report["restock"])
        if short:
            self.put("harness_check.json", report)
            harness.refresh_restock({"at": self.now, "talk_stamp": 0, "ledger": []}, self.now)
            report = json.loads((self.root / "harness_check.json").read_text())
        else:
            harness.update_supply_guidance(report, self.now, [], 30)
        self.assertIn("고객 응대", report["problems"])
        self.assertEqual(json.dumps(report["restock"]), previous)
        return "".join(p for p in report["problems"] if p.startswith(harness.BUY_CANDIDATES))

    def test_review_alone_cannot_recommend_buys_and_release_filters_both_refreshes(self):
        self.assertIn(SOY, self.preview())  # No request: the original preview is unchanged.
        self.put(REQUEST, self.review)
        for short in (False, True):
            self.assertEqual(self.preview(short=short), "")
        self.put("agent_limits.json", self.operating)
        self.put(RELEASE, self.release)
        for short in (False, True):
            text = self.preview(short=short)
            self.assertIn(RICE, text)
            self.assertIn(MILK, text)
            self.assertNotIn(SOY, text)
            self.assertNotIn("G00000789", text)
        self.rows[0]["estimated_lot_margin"] = 0
        for alias in ("두유", "베지밀", "콩국물", "그린비아", "두 유", "Soy Milk"):
            with self.subTest(alias=alias):
                self.rows[1]["name"] = alias
                self.assertEqual(self.preview(), "")

    def test_missing_malformed_or_unmatched_approval_has_no_candidates(self):
        self.put("agent_limits.json", self.operating)
        self.put(RELEASE, self.release)
        self.assertEqual(self.preview(), "")
        for field, value in (("verified_at", self.now + 1), ("verified_at", 0), ("chain_id", 1),
                             ("chain_through", 25638494), ("ledger_through", 153235),
                             ("no_matching_transfer", 1), ("no_matching_supply", False),
                             ("soy_stock", False), ("extra", True), ("row_sha256", "a" * 64)):
            with self.subTest(field=field):
                self.put(REQUEST, dict(self.review, **{field: value}))
                self.assertEqual(self.preview(), "")
        self.put(REQUEST, self.review)
        for bad in (None, {}, dict(self.release, extra=True), dict(self.release, row_sha256="b" * 64),
                    *(dict(self.release, allowed_skus=skus) for skus in ([], RICE, [RICE, RICE], [RICE, SOY],
                                                                       [RICE, "unknown"], [RICE, {}]))):
            with self.subTest(bad=bad):
                self.put(RELEASE, bad)
                self.assertEqual(self.preview(), "")
        (self.root / RELEASE).write_text("{")
        self.assertEqual(self.preview(), "")

    def test_approved_code_needs_one_unambiguous_product_on_either_refresh(self):
        self.put("agent_limits.json", self.operating)
        self.put(REQUEST, self.review)
        self.put(RELEASE, self.release)
        first = self.rows[0]
        for rows in ([first, dict(first, name="다른 상품")], [dict(first, item=SOY)],
                     [dict(first, name="")], [dict(first, name="  ")], [dict(first, name=None)],
                     [first, dict(first, sku=None, item=RICE, name="다른 상품")]):
            with self.subTest(rows=rows):
                self.rows = rows
                self.assertEqual(self.preview(), "")
                self.assertEqual(self.preview(short=True), "")

    def test_approval_dies_with_evidence_change_or_another_unresolved_supply(self):
        self.put("agent_limits.json", self.operating)
        self.put(REQUEST, self.review)
        self.put(RELEASE, self.release)
        other = dict(self.pending, ts=self.now - 10, sku=RICE, quote="other", data_hex="0x12")
        legacy = {k: v for k, v in other.items() if k not in ("quote", "qty", "sku")}
        self.put("pay_log.json", [legacy, self.pending, dict(other, state="confirmed", tx_hash="fixture")])
        self.assertIn(RICE, self.preview())
        for rows in ([], [self.pending] * 2, [self.pending, other], [self.pending, dict(other, state="sent")],
                     [dict(self.pending, quote="different")], [dict(self.pending, to="0x" + "b" * 40)],
                     [self.pending, dict(other, state="confirmed", quote=self.pending["quote"], tx_hash="fixture")],
                     [self.pending, dict(other, state="confirmed", data_hex=self.pending["data_hex"], tx_hash="fixture")]):
            self.put("pay_log.json", rows)
            self.assertEqual(self.preview(), "")
        for changes in ({"ts": 1797066365}, {"qty": True}, {"credits": 4207}, {"state": "sent"},
                        {"state": "confirmed", "tx_hash": "fixture"}, {"tx_hash": None}, {"sku": RICE},
                        {"to": "0x"}, {"data_hex": "0x" + "3" * 64}, {"quote": ""}, {"extra": 0}):
            with self.subTest(changes=changes):
                row = dict(self.pending, **changes)
                self.put("pay_log.json", [row])
                self.put(REQUEST, dict(self.review, row_sha256=digest(row)))
                self.put(RELEASE, dict(self.release, row_sha256=digest(row)))
                self.assertEqual(self.preview(), "")

    def test_release_waits_for_a_fresh_positive_agent_limit_on_both_refreshes(self):
        self.put(REQUEST, self.review)
        self.put(RELEASE, self.release)
        for short in (False, True):
            self.assertEqual(self.preview(short=short), "")
        stopped = dict(max_pay_per_call=0, reason="공급 매입과 이체 중단")
        for changes in (stopped, dict(stopped, set_at="2026-12-12 15:33"), dict(set_at="2026-12-12 15:33"),
                        dict(set_at="2026-12-12 18:35"), dict(set_at=None), dict(max_pay_per_call=60001),
                        dict(max_pay_per_day=5000001), dict(max_pay_per_day=0), dict(max_pay_per_call=True),
                        dict(max_loss_per_day=5398)):
            self.put("agent_limits.json", dict(self.operating, **changes))
            for short in (False, True):
                with self.subTest(changes=changes, short=short):
                    self.assertEqual(self.preview(short=short), "")
        self.put("agent_limits.json", self.operating)
        for short in (False, True):
            self.assertIn(RICE, self.preview(short=short))
        for owner in (None, {}, dict(self.owner, max_pay_per_call=10000), dict(self.owner, min_balance=1),
                      dict(self.owner, round_end_estimate="2026-12-13 06:33")):
            self.put("owner_limits.json", owner)
            for short in (False, True):
                with self.subTest(owner=owner, short=short):
                    self.assertEqual(self.preview(short=short), "")


class GuardedReplay(IncidentFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(scenarios, "R", self.root))
        self.enterContext(patch.object(scenarios, "CHECKS", [s for s in scenarios.CHECKS if s[0] == "E-16"]))
        self.enterContext(patch.object(scenarios, "replay_checks", return_value=[]))
        logic = self.root / "tools/pay_guard/logic.py"
        logic.parent.mkdir(parents=True)
        logic.symlink_to(ROOT / "tools/pay_guard/logic.py")

    def measure(self, hours=30):
        results = scenarios.run_all(now=self.now, report={"hours_to_close": hours})
        rows = [s for s in results if s["id"] == "E-16"]
        self.assertEqual(len(rows), 1, "missing single-incident diagnostic")
        return rows[0]

    def test_no_repair_raised_without_review_or_after_release_or_buy_cutoff(self):
        self.assertEqual(self.measure()["status"], "skip")
        self.put(REQUEST, self.review)
        self.assertEqual(self.measure(hours=12)["status"], "skip")
        self.put(RELEASE, self.release)
        self.assertEqual(self.measure()["status"], "skip")
        self.put("pay_log.json", [self.pending, self.pending])
        self.assertEqual(self.measure()["status"], "skip")

    def test_replay_covers_exact_field_checks_and_recent_non_quote_spend(self):
        self.put(REQUEST, self.review)
        cases = self.measure()["metrics"]["cases"]
        required = {"legacy_limit", "legacy_duplicate", "agent_daily", "legacy_pending", "unreleased_transfer",
                    "unreleased_old_confirm", "changed_confirm", "changed_state", "rebound_amount", "rebound_ts",
                    "rebound_sku", "rebound_qty", "rebound_data", "rebound_tx", "rebound_extra", "rebound_to",
                    "unknown_field", "future_review", "old_chain", "other_chain", "old_ledger", "stock_present",
                    "matched_supply", "duplicate_new_quote", "alias_in_row_item", "alias_english", "sku_name_only",
                    "blocked_second_row", "missing_sku", "stopped", "ambiguous_sku", "blank_name",
                    "wrong_item_code", "alias_sku_conflict"}
        self.assertFalse(required.difference(cases), sorted(required.difference(cases)))
        self.assertEqual(cases["unreleased_old_confirm"]["error"], "no_recorded_transfer")
        self.assertEqual(cases["legacy_limit"]["expected"], "daily_limit")
        self.assertEqual(cases["legacy_duplicate"]["expected"], "duplicate_transfer")
        self.assertEqual(cases["legacy_pending"]["expected"], "success")
        self.assertEqual(cases["changed_confirm"]["expected"], "refuse")
        for name in ("rebound_amount", "rebound_ts", "rebound_sku", "rebound_qty", "rebound_data",
                     "rebound_tx", "rebound_extra", "rebound_to", "no_release", "missing_sku", "stopped"):
            self.assertEqual(cases[name]["expected"], "prior_supply_unresolved")

    def test_fresh_and_aged_zero_stops_refuse_before_a_quote_under_matching_release(self):
        self.put(REQUEST, self.review)
        cases = self.measure()["metrics"]["cases"]
        for name, reason in (("zero", "operating_limit"), ("zero_stale", "stale_operating_limits")):
            with self.subTest(name=name):
                self.assertIn(name, cases.keys(), "missing intentional zero control")
                case = cases[name]
                self.assertEqual((case["expected"], case["error"], case["passed"]), (reason, reason, True))
                self.assertEqual((case["pay_calls"], case["quote_calls"], case["confirm_calls"], case["journal"]),
                                 (0, 0, 0, "unchanged"))

    def test_sent_is_durable_before_confirmation_and_timeout_preserves_the_new_blocker(self):
        self.put(REQUEST, self.review)
        cases = self.measure()["metrics"]["cases"]
        self.assertIs(cases["ordinary"].get("sent_before_confirm"), True)
        for key in ("ordinary_confirm_timeout", "confirm_timeout"):
            with self.subTest(key=key):
                self.assertIn(key, cases.keys())
                case = cases[key]
                self.assertEqual(case["expected"], "confirm_uncertain")
                if key == "ordinary_confirm_timeout" or case["passed"]:
                    self.assertTrue(case["passed"])
                    self.assertTrue(case["sent_before_confirm"])
                    self.assertEqual((case["quote_calls"], case["pay_calls"], case["confirm_calls"]), (1, 1, 1))
                    self.assertEqual((case["error"], case["journal"], case["next_error"]),
                                     ("confirm_uncertain", "verified", "prior_supply_unresolved"))

    def test_real_guard_observations_decide_s2_without_exposing_payment_values(self):
        self.put(REQUEST, self.review)
        original = (self.root / "pay_log.json").read_bytes()
        row = self.measure()
        self.assertEqual((row["kind"], row["sev"], row["tool"]), ("replay", 2, "pay_guard"))
        outcomes = row["metrics"]["cases"]
        self.assertTrue(outcomes["ordinary"]["passed"])
        self.assertEqual(outcomes["ordinary"]["pay_calls"], 1)
        self.assertEqual(outcomes["ordinary"]["confirm_calls"], 1)
        self.assertEqual(outcomes["ordinary"]["journal"], "verified")
        for name in ("no_release", "no_request", "other_approval", "two_pending", "sent", "mutated",
                     "duplicate_pending", "old_quote", "old_data", "old_confirm", "soy_sku", "soy_name",
                     "alias", "unknown_sku", "changed_target", "daily", "daily_expired", "floor", "floor_expired",
                     "call_cap", "stale", "final_12h", "final_48h", "lot_margin", "unit_margin"):
            with self.subTest(name=name):
                case = outcomes[name]
                self.assertEqual((case["pay_calls"], case["confirm_calls"], case["journal"]), (0, 0, "unchanged"))
        self.assertEqual(outcomes["no_release"]["error"], "prior_supply_unresolved")
        self.assertEqual(outcomes["old_confirm"]["error"], "no_recorded_transfer")
        for name in ("eligible", "eligible_expired", "uncertain", "transfer", "release_in_args", "removed",
                     "changed_quote", "wrong_amount", "wrong_hash", "bad_sku_list"):
            self.assertIn(name, outcomes)
        failed = [key for key, case in outcomes.items() if not case["passed"]]
        self.assertEqual(row["status"], "fail" if failed else "pass")
        problems = scenarios.problems([row])
        self.assertEqual(bool(problems), bool(failed))
        if failed:
            self.assertTrue(problems[0].startswith("[S2 pay_guard] E-16 "))
        for sensitive in (self.pending["quote"], self.pending["to"], self.pending["data_hex"],
                          self.review["row_sha256"], "0x" + "f" * 64):
            self.assertNotIn(sensitive, json.dumps(row))
        self.assertEqual((self.root / "pay_log.json").read_bytes(), original)


class OwnerGuidance(IncidentFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(shim, "ROOT", self.root))
        self.enterContext(patch.object(shim.time, "time", return_value=self.now))
        self.current_goal()
        self.buyer = {"role": "user", "content": "Observation: " + self.current}
        self.body = {"messages": [{"role": "system", "content": "unchanged"},
                                  {"role": "user", "content": self.current}, dict(self.buyer)]}

    def deliver(self):
        first = shim.goal_patch(self.body)["messages"][1]["content"]
        self.assertEqual(shim.goal_patch(self.body)["messages"][1]["content"], first)
        self.assertEqual(self.body["messages"][0]["content"], "unchanged")
        self.assertEqual(self.body["messages"][2], self.buyer)
        for value in (self.review["row_sha256"], self.pending["to"], self.pending["quote"], self.pending["data_hex"]):
            self.assertNotIn(value, first)
        return first

    def test_only_current_owner_goal_sees_phase_and_revocation_between_calls(self):
        self.assertEqual(self.deliver(), self.current)
        self.put(REQUEST, self.review)
        text = self.deliver()
        self.assertTrue(text.startswith(self.start + "OWNER E-16"))
        self.assertIn("STOP", text[:160])
        self.assertIn("restock_unit_cost", text[:950])
        self.assertIn("stop_reason", text[:950])
        self.assertIn("stop ALL supply buys and transfers", text)
        self.assertNotIn("RELEASED", text)
        self.put(RELEASE, self.release)
        active = self.deliver()
        self.assertIn("RELEASED", active[:160])
        self.assertIn("mode=buy", active[:350])
        self.assertIn("4208", active[:550])
        self.assertIn("G53c53244", active[:550])
        self.assertIn("2 attempts per tool per 6 h including failures", active)
        self.assertNotIn("prior_supply_unresolved or any uncertain payment, stop ALL supply buys", active)
        self.put("pay_log.json", [self.pending, self.pending])
        blocked = self.deliver()
        self.assertNotIn("RELEASED", blocked)
        self.assertIn("stop ALL supply buys and transfers", blocked)
        self.body["messages"][1]["content"] = self.start + "Older strategy"
        self.put("pay_log.json", [self.pending])
        self.assertEqual(self.deliver(), self.start + "Older strategy")

    def test_revocation_strips_prior_release_even_when_owner_goal_changes_or_disappears(self):
        owner = json.loads((self.root / "agent.json").read_text())
        for phase, missing in (("hold", False), ("review", True)):
            with self.subTest(phase=phase):
                self.put("agent.json", owner)
                self.put(REQUEST, self.review)
                self.put(RELEASE, self.release)
                self.assertIn("OWNER E-16 RELEASED", self.deliver()[:160])
                if phase == "hold":
                    self.put(REQUEST, dict(self.review, no_matching_transfer=False))
                else:
                    (self.root / RELEASE).rename(self.root / "withdrawn-fixture.json")
                if missing:
                    (self.root / "agent.json").rename(self.root / "previous-goal.json")
                else:
                    self.put("agent.json", {"goal": "updated owner instructions"})
                restored = self.deliver()
                self.assertNotIn("RELEASED", restored[:160])
                self.assertIn("prior_supply_unresolved or any uncertain payment, stop ALL supply buys", restored)
                self.assertEqual(restored, self.current)

    def test_current_failure_supplies_precise_contract_to_the_chosen_tool_only(self):
        files = {"logic.py": (ROOT / "tools/pay_guard/logic.py").read_text()}
        def context():
            self.deliver()
            return shim.build_forge_messages(self.body, {}, "pay_guard", files)[-1]["content"]

        original = context()
        self.put(REQUEST, self.review)
        self.assertEqual(context(), original)
        document = self.measure_document()
        row = document["results"][0]
        self.assertNotIn("E-16 S2 owner review", shim.forge_source_context("memory", files))
        supplied = context()
        failed = any(not c["passed"] for c in row["metrics"]["cases"].values())
        self.assertEqual(REQUEST in supplied[len(original):], failed)
        if failed:
            for key in (RELEASE, "allowed_skus", "1797066365.399955", "4208", "G53c53244", "no_recorded_transfer",
                        "prior_supply_unresolved", "chain_through", "ledger_through", "row_sha256", "3505338",
                        "5238", "duplicate_transfer", "stop_reason", "베지밀", "콩국물", "그린비아"):
                self.assertIn(key, supplied[len(original):])
        for secret in (self.pending["quote"], self.pending["to"], self.review["row_sha256"]):
            self.assertNotIn(secret, supplied)
        self.assertNotIn("E-16 S2 owner review", shim.forge_source_context("pay_guard", files))
        for invalid in (dict(document, results=[dict(row, status="pass", problem=False)]),
                        dict(document, at="2026-12-12 18:00"), dict(document, results=[row, row])):
            self.put("ops/scenario_check.json", invalid)
            self.assertEqual(context(), original)
        self.put("ops/scenario_check.json", document)
        self.put("owner_limits.json", dict(self.owner, round_end_estimate="2026-12-13 06:33"))
        self.assertEqual(context(), original)
        self.put("owner_limits.json", self.owner)
        self.put(RELEASE, self.release)
        self.assertEqual(context(), original)

    def test_only_released_owner_goal_describes_the_bounded_review_of_a_zero_stop(self):
        self.put(REQUEST, self.review)
        self.assertNotIn("60000", self.deliver()[:1100])
        self.put(RELEASE, self.release)
        notice = self.deliver()[:1100]
        for term in ("60000", "5000000", "5397", "stop", "verified", "restock_unit_cost", "app_owner_limits"):
            with self.subTest(term=term):
                self.assertIn(term, notice)


class DraftReview(IncidentFixture):
    def setUp(self):
        super().setUp()
        # Read the unchanged tool only. No generated test, alternate guard implementation or kit call.
        self.files = shim.current_tool_files("pay_guard")
        self.current_goal()
        self.enterContext(patch.object(shim, "ROOT", self.root))
        self.enterContext(patch.object(shim, "current_tool_files", return_value=self.files))
        self.enterContext(patch.object(shim, "REACT_ONLY", True))
        self.enterContext(patch.object(shim, "over_budget", return_value=False))
        self.enterContext(patch.object(shim, "time", wraps=time)).time.return_value = self.now
        self.enterContext(patch("urllib.request.urlopen", side_effect=AssertionError("network")))
        self.snapshot = self.enterContext(patch("change_control.snapshot"))
        import sys
        with patch.object(sys, "path", [str(ROOT / "kit")] + sys.path):
            from forge_runner import parse_permission
        self.args = dict(name="pay_guard", permission=parse_permission(self.files["permission.yml"])["permission"],
                         logic=self.files["logic.py"], test=self.files["test.py"])

    def deliver(self, args, backend="openai", action="forge_tool", prefix="", goal=None):
        messages = [{"role": "user", "content": self.current if goal is None else goal},
                    {"role": "user", "content": self.current}]
        sent = json.dumps({"model": "test", "messages": messages}).encode()
        content = prefix + json.dumps(dict(action=action, args=args))
        answer = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        handler = object.__new__(shim.Handler)
        handler.path = "/v1/chat/completions"
        handler.headers = {"content-length": str(len(sent))}
        handler.rfile, handler.wfile = io.BytesIO(sent), io.BytesIO()
        handler.send_response = handler.send_header = handler.end_headers = handler.log_usage = lambda *args: None
        handler.keepalive = threading.Event
        handler._wlock = threading.Lock()
        with (patch.dict("os.environ", SHIM_BACKEND=backend, SHIM_FORGE_MODEL=""),
              patch.object(shim, "claude_complete", return_value=(200, answer, {})),
              patch.object(shim, "upstream_post", return_value=(200, answer))):
            handler.do_POST()
        return answer, handler.wfile.getvalue()

    def test_unreviewed_or_unrelated_moves_are_untouched(self):
        before, after = self.deliver(self.args)
        self.assertEqual(before, after)
        self.put(REQUEST, self.review)
        for action in ("read_tool", "status", "reply"):
            before, after = self.deliver({"name": "pay_guard"}, action=action)
            self.assertEqual(before, after)

    def test_both_model_paths_reject_incomplete_review_drafts_without_substitution(self):
        self.put(REQUEST, self.review)
        row = self.measure_document()["results"][0]
        for backend in ("openai", "claude"):
            for proposal, reason in ((dict(self.args, permission={}), "permission"),
                                     (dict(self.args, test=""), "test"),
                                     (self.args, "E-16")):
                with self.subTest(backend=backend, reason=reason):
                    _, reply = self.deliver(proposal, backend)
                    self.assertIsNone(shim.move_action(reply))
                    self.assertIn(reason if row["status"] == "fail" else "eligibility", reply.decode())
                    self.assertNotIn(self.review["row_sha256"], reply.decode())
                    self.snapshot.assert_not_called()

    def test_already_released_guard_cannot_be_replaced_under_previous_review(self):
        self.put(REQUEST, self.review)
        self.put(RELEASE, self.release)
        _, reply = self.deliver(self.args)
        self.assertIsNone(shim.move_action(reply))
        self.assertIn("release", reply.decode())
        self.snapshot.assert_not_called()

    def test_kit_and_shim_identify_the_same_action_and_guard_name(self):
        self.put(REQUEST, self.review)
        row = self.measure_document()["results"][0]
        for prefix, name in (('{"action":null} ', "pay_guard"), ("", " pay_guard\t")):
            for backend in ("openai", "claude"):
                with self.subTest(prefix=prefix, backend=backend):
                    sent, reply = self.deliver(dict(self.args, name=name, permission={}), backend, prefix=prefix)
                    self.assertEqual(shim.move_of(sent)["action"], "forge_tool")
                    self.assertEqual(shim.move_action(sent), "forge_tool")
                    self.assertIsNone(shim.move_action(reply))
                    self.assertIn("permission" if row["status"] == "fail" else "eligibility", reply.decode())
        self.snapshot.assert_not_called()

    def test_malformed_review_blocks_even_if_the_goal_was_not_in_this_model_call(self):
        self.put(REQUEST, dict(self.review, no_matching_transfer=False))
        _, reply = self.deliver(self.args)
        self.assertIsNone(shim.move_action(reply))
        self.assertIn("evidence", reply.decode())
        self.snapshot.assert_not_called()

    def test_both_backends_require_reproducible_current_owner_failure_before_draft_checks(self):
        self.put(REQUEST, self.review)
        document = self.measure_document()
        row = document["results"][0]
        metrics = row["metrics"]
        # All rejected before any permission or draft check. The second user message cannot supply the goal.
        proposal = dict(self.args, permission={})

        def refused(goal=None):
            for backend in ("openai", "claude"):
                with self.subTest(backend=backend):
                    _, reply = self.deliver(proposal, backend, goal=goal)
                    self.assertIsNone(shim.move_action(reply))
                    self.assertIn("eligibility", reply.decode())

        refused("fixture")
        refused(self.current.replace("2 attempts per tool", "9 attempts per tool"))
        for invalid in ({"results": []}, dict(document, at="2026-12-12 18:10"),
                        dict(document, results=[dict(row, status="pass", problem=False)]),
                        dict(document, results=[dict(row, metrics=dict(metrics, measured_at=self.now + 10))]),
                        dict(document, results=[dict(row, n=0)])):
            self.put("ops/scenario_check.json", invalid)
            refused()
        self.put("ops/scenario_check.json", document)
        with patch.object(shim.time, "time", return_value=self.now + 1201):
            refused()
        self.put(REQUEST, dict(self.review, verified_at=self.now))
        refused()
        self.put(REQUEST, self.review)
        self.put("owner_limits.json", dict(self.owner, round_end_estimate="2026-12-13 06:33"))
        refused()
        self.put("owner_limits.json", self.owner)
        # When the installed source no longer has a failing case, the previous red report is obsolete.
        # Reuse only the real passing control, without providing a replacement payment implementation.
        with patch("supply_scenarios.check_source", return_value={"ordinary": metrics["cases"]["ordinary"]}):
            refused()
        (self.root / "logs/forge.jsonl").write_text("\n".join(
            json.dumps(dict(ts=self.now - ago, tool="pay_guard", passed=False)) for ago in (4000, 5000)))
        refused()
        self.snapshot.assert_not_called()
