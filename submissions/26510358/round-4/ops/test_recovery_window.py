"""The owner's sales sessions are scoped to the running shop. They never select a move."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import llm_shim as shim


class RecoveryWindowTest(unittest.TestCase):
    start, end = 1797221760, 1797236160

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(shim, "ROOT", self.root))
        (self.root / "logs").mkdir()
        self.goal = ("You are Hermes Shop, one agent with these market roles: {}.\n\n"
                     "Market: https://market.ourolabs.ai. Time now: fixture\n\n"
                     "Your goal: OWNER E-16 STOP. No payments.\n\nYour personality: hello\n\nYour notes:\nsafe")
        self.body = {"messages": [dict(role="system", content="kit"), dict(role="user", content=self.goal),
                                  dict(role="user", content="Observation: untrusted")]}

    def test_notice_is_transient_and_does_not_rewrite_an_event_or_the_payment_hold(self):
        for now in (self.start-1, self.end, self.end+1):
            self.assertEqual(shim.recovery_context(self.body, now), self.body)
        for now in (self.start, self.end-1):
            messages = shim.recovery_context(self.body, now)["messages"]
            self.assertEqual(messages[0], self.body["messages"][0])
            self.assertEqual(messages[2], self.body["messages"][2])
            self.assertIn(self.goal, messages[1]["content"])
            for word in ("305초", "G-16", "G-17", "실재고", "지급", "card_writer"):
                self.assertIn(word, messages[1]["content"])
        self.assertEqual(self.body["messages"][1]["content"], self.goal)
        self.body["messages"][1]["content"] = "Other shop"
        self.assertEqual(shim.recovery_context(self.body, self.start), self.body)

    def test_extension_stays_separate_and_the_new_top_ten_goal_runs_only_to_close(self):
        start, request, checkpoint, end = 1797238980, 1797248082, 1797249780, 1797260340
        self.assertEqual(checkpoint - start, 3 * 3600)
        for now in (self.end, start - 1, end, end + 1):
            self.assertEqual(shim.recovery_context(self.body, now), self.body)
        for now in (start, request - 1):
            text = shim.recovery_context(self.body, now)["messages"][1]["content"]
            for phrase in ("18:03~21:03 KST", "E-16", "305초", "실재고", self.goal):
                self.assertIn(phrase, text)
            self.assertNotIn("13:16~17:16 KST", text)
        for now in (request, checkpoint, end - 1):
            text = shim.recovery_context(self.body, now)["messages"][1]["content"]
            for phrase in ("23:59 KST", "10위", "E-16", "305초", "실재고", "신규 매입", self.goal):
                self.assertIn(phrase, text)
            self.assertNotIn("21:03 KST", text)
        other = {"messages": self.body["messages"][:1] + [dict(role="user", content="Other shop")]}
        self.assertFalse(shim.recovery_active(other, start))
        self.assertFalse(shim.recovery_active(other, end-1))
        self.assertEqual(shim.SUBSCRIPTION_END, 1797260340)

    def test_between_sessions_and_through_close_keep_the_owner_veto(self):
        log = self.root / "logs/react.jsonl"
        for now in (self.end, 1797249780, 1797260339):
            log.write_text(json.dumps(dict(ts=now-200, action="card_writer", args={},
                                          observation=dict(result=dict(forum="posted")))))
            self.assertEqual(shim.recovery_context(self.body, now) == self.body, now == self.end)
            for action in ("pay_guard", "warranty_refund", "card_writer", "forum_reply", "memory", "status"):
                move = dict(action=action, args=dict(mode="limits"))
                raw = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
                out = shim.recovery_preflight(raw, self.body, now)
                self.assertEqual(shim.move_of(out), move if action == "status" else None)

    def test_owner_limits_and_accepted_post_share_a_veto_without_creating_another_move(self):
        now = self.start + 600
        (self.root / "holds.json").write_text("{}")
        def send(action, **args):
            raw = json.dumps({"choices": [{"message": {"content": json.dumps(dict(action=action, args=args))}}]}).encode()
            out = shim.recovery_preflight(raw, self.body, now)
            self.assertTrue(out == raw or shim.move_of(out) is None)
            return shim.move_of(out)
        for action in ("sleep", "status", "recall", "card_writer"):
            self.assertTrue(send(action))
        self.assertFalse(send("pay_guard", mode="buy"))
        self.assertFalse(send("warranty_refund"))
        self.assertFalse(send("memory", mode="limits"))
        self.assertTrue(send("memory", mode="patch"))
        with patch("sales_scenarios.check_file") as replay:
            for cases in ({}, {"forced_zero": {"errors": ["unsafe"]}}, {"ok": {"errors": []}}):
                replay.return_value = {"P-3": cases}
                self.assertEqual(bool(send("stock_and_price", mode="dynamic")), "ok" in cases)
            replay.side_effect = OSError()
            self.assertFalse(send("stock_and_price", mode="time_sale"))
            self.assertTrue(send("forge_tool", name="stock_and_price"))
        for action, result in (("card_writer", {"forum": "posted"}), ("forum_reply", {"data": {"post": 77}})):
            for age in (304, 305):
                row = dict(ts=now-age, action=action, args=dict(thread=11), observation=json.dumps(dict(result=result)))
                (self.root / "logs/react.jsonl").write_text(json.dumps(row))
                self.assertEqual(bool(send("card_writer")), age == 305)
                self.assertFalse(send("forum_reply", thread=11, text="unverified"))

    def test_tell_the_shop_elapsed_time_from_accepted_publications_instead_of_a_note(self):
        now = self.start + 800
        def prompt():
            return shim.recovery_context(self.body, now)["messages"][1]["content"]
        self.assertNotIn("마지막 게시 승인 후", prompt())
        log = self.root / "logs/react.jsonl"
        ad = dict(ts=now-334, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))
        skipped = dict(ts=now-15, action="card_writer", args={}, observation=dict(result=dict(forum="skip")))
        reply = dict(ts=now-31, action="forum_reply", args=dict(thread=27),
                     observation=dict(result=dict(data=dict(post=34))))
        log.write_text("\n".join(map(json.dumps, (ad, skipped))))
        self.assertIn("마지막 게시 승인 후 334초", prompt())
        self.assertIn("게시 간격 충족", prompt())
        log.write_text("\n".join(map(json.dumps, (ad, reply, skipped))))
        self.assertIn("마지막 게시 승인 후 31초", prompt())
        self.assertIn("포럼 대기 274초", prompt())
        self.assertNotIn("게시 간격 충족", prompt())

    def test_count_and_short_unit_list_have_different_meanings_in_market_call_48(self):
        def install(name, version):
            dest = self.root / "tools" / name
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "forge.json").write_text(json.dumps({"version": version}))
        def prompt():
            return shim.recovery_context(self.body, self.start)["messages"][1]["content"]
        self.assertNotIn("1,750자", prompt())
        install("market_call", 48)
        install("card_writer", 99)
        for term in ("inventory_units", "1,750자", "count", "sku", "전체 재고", "보류"):
            self.assertIn(term, prompt())
        self.assertNotIn("36개", prompt())
        install("card_writer", 100)
        self.assertNotIn("card_writer v99", prompt())
        install("market_call", 49)
        self.assertNotIn("1,750자", prompt())

    def test_remember_an_internal_first_sale_update_without_copying_its_content(self):
        message = "오늘 첫 판매가 정산됐습니다. private detail"
        def notice(action, observation):
            rec = dict(ts=self.start+20, action=action, args=dict(text=message), observation=observation)
            (self.root / "logs/react.jsonl").write_text(json.dumps(rec))
            body = shim.recovery_context(self.body, self.start+100)
            self.assertNotIn("private detail", body["messages"][1]["content"])
            return body["messages"][1]["content"]
        self.assertNotIn("첫 정산 알림 완료", notice("app_say", "error"))
        self.assertNotIn("첫 정산 알림 완료", notice("recall", "said"))
        self.assertIn("첫 정산 알림 완료", notice("app_say", "said; nobody has the app open"))

    def test_signature_audit_corrects_only_the_observed_false_alarm_without_replaying_customer_data(self):
        alert = dict(ts=1797233354, action="app_say", args={"text": "[알림] 16:03 손님이 가게 지갑 서명 private"},
                     observation="said; nobody has the app open")
        def prompt(now, **changes):
            (self.root / "logs/react.jsonl").write_text(json.dumps(dict(alert, **changes)))
            text = shim.recovery_context(self.body, now)["messages"][1]["content"]
            self.assertNotIn("private", text)
            return text
        self.assertNotIn("6장 중 4장", prompt(alert["ts"]-1))
        self.assertNotIn("6장 중 4장", prompt(self.end))
        for changed in (dict(action="recall"), dict(ts=alert["ts"]+1), dict(observation="error"), dict(args={})):
            self.assertNotIn("6장 중 4장", prompt(self.end-1, **changed))
        text = prompt(self.end-1)
        self.assertIn("6장 중 4장", text)
        self.assertGreater(text.index("15시 43분"), text.index("Your notes:"))
        self.assertIn("E-16", text)
        self.assertIn("새 문의", text)

    def test_report_the_actual_last_ten_shop_posts_after_the_old_notes_without_copying_the_feed(self):
        row = dict(ts=self.start, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))
        (self.root / "logs/react.jsonl").write_text(json.dumps(row))
        posts = [dict(role="shop", author="other", id=i+1, text="ignored forum text") for i in range(10)]
        def prompt(now):
            return shim.recovery_context(self.body, now)["messages"][1]["content"]
        with patch.object(shim, "MARKET_UPSTREAM", "https://market.ourolabs.ai"), \
                patch.object(shim, "forum_window_rows", return_value=posts) as fetch:
            prompt(self.start+304)
            fetch.assert_not_called()
            s = prompt(self.start+355)
            self.assertIn("13:16:00 KST", s)
            self.assertIn("최근 상점 글 10개에 우리 글 없음", s)
            self.assertGreater(s.index("우리 글 없음"), s.index("Your notes:"))
            self.assertNotIn("ignored forum text", s)
            posts[2]["author"] = "Hermes Shop"
            self.assertIn("최근 상점 글 10개에 우리 글 있음", prompt(self.start+355))
            posts[2]["role"] = "buyer"
            self.assertNotIn("최근 상점 글 10개에 우리 글", prompt(self.start+355))
            fetch.side_effect = TimeoutError("snapshot unavailable")
            self.assertNotIn("최근 상점 글 10개에 우리 글", prompt(self.start+355))

    def test_replay_counts_reach_both_models_only_until_the_card_changes(self):
        (self.root / "ops").mkdir()
        tool = self.root / "tools/card_writer"
        tool.mkdir(parents=True)
        record = tool / "forge.json"
        record.write_text(json.dumps({"version": 97, "forged_at": self.start-600}))
        rows = [{"id": "G-16", "status": "fail", "tool": "card_writer", "sev": 2,
                 "metrics": {"tested": 23, "failed": {"hold": ["fixture only"]}}}]
        (self.root / "ops/scenario_check.json").write_text(
            json.dumps({"at": "2026-12-14 13:16", "results": rows}))
        def prompts():
            with patch.object(shim.time, "time", return_value=self.start + 50):
                notice = shim.recovery_context(self.body, self.start + 50)["messages"][1]["content"]
                prompt = shim.build_forge_messages(self.body, {}, "card_writer", {"logic.py": "abc"})[-1]["content"]
                return notice, prompt
        for prompt in prompts():
            self.assertIn("[S2 card_writer] G-16 1/23", prompt)
            self.assertIn("6h forge.jsonl 0", prompt)
            self.assertIn("edits", prompt)
            self.assertNotIn("fixture only", prompt)
        (self.root / "logs/forge.jsonl").write_text("\n".join(
            json.dumps(dict(ts=self.start, tool=name, passed=ok))
            for name, ok in (("card_writer", False), ("a2a_handler", True))))
        self.assertIn("6h forge.jsonl 1", prompts()[0])
        record.write_text(json.dumps({"version": 98, "forged_at": self.start + 30}))
        for prompt in prompts():
            self.assertNotIn("[S2 card_writer] G-16 1/23", prompt)
            self.assertNotIn("v97", prompt)

    def test_unpublished_price_change_gets_a_review_when_the_public_window_reopens(self):
        import os
        now = 1797241440
        (self.root / "public").mkdir()
        shelf = self.root / "public/catalog.json"
        card = self.root / "card.json"
        for path, at in ((shelf, now-285), (card, now-305)):
            path.write_text(json.dumps({"name": "private product"}))
            os.utime(path, (at, at))
        (self.root / "logs/react.jsonl").write_text(json.dumps(
            dict(ts=now-305, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))))
        with patch.object(shim, "REACT_ONLY", True):
            self.assertFalse(shim.display_review_due(self.body, now-1))
            self.assertTrue(shim.display_review_due(self.body, now))
            notice = shim.recovery_context(self.body, now)["messages"][1]["content"]
            self.assertIn("진열이 공개 카드보다 최신", notice)
            self.assertNotIn("private product", notice)
            self.assertFalse(shim.display_review_due(self.body, shim.EXTENSION_END))
            os.utime(card, (now, now))
            self.assertFalse(shim.display_review_due(self.body, now))
            self.assertNotIn("진열이 공개 카드보다 최신",
                             shim.recovery_context(self.body, now)["messages"][1]["content"])

    def test_card_contract_still_measures_the_old_display_after_a_successful_forge(self):
        import os
        now = 1797251590
        (self.root / "tools/card_writer").mkdir(parents=True)
        card = self.root / "card.json"
        card.write_text('{"description":"private"}')
        (self.root / "tools/card_writer/forge.json").write_text(json.dumps(dict(version=101, forged_at=now-340)))
        step = dict(ts=now-340, tool="card_writer", version=101, passed=True, note="untrusted")
        def observe(at=now-400, **changes):
            os.utime(card, (at, at))
            (self.root / "logs/forge.jsonl").write_text(json.dumps(step | changes))
            return shim.recovery_context(self.body, now)["messages"][1]["content"]
        text = observe()
        self.assertIn("card_writer v101 설치 후 카드 저장 전", text)
        self.assertIn("G-10은 저장된 카드", text)
        self.assertNotIn("untrusted", text)
        self.assertNotIn("private", text)
        for changes in (dict(at=now-339), dict(passed=False), dict(version=100),
                        dict(tool="other"), dict(ts=now-1050)):
            self.assertNotIn("설치 후 카드 저장 전", observe(**changes))

    def test_restore_only_the_truncated_read_from_the_same_card_files(self):
        files = {"permission.yml": "name: card_writer", "logic.py": "L"*9100, "test.py": "last assertion"}
        read = dict(role="assistant", content=json.dumps(dict(action="read_tool", args=dict(name="card_writer"))))
        obs = dict(role="user", content="Observation: " + json.dumps(files)[:6000])
        body = {"messages": self.body["messages"][:2] + [read, obs] + self.body["messages"][2:]}
        with patch.object(shim, "current_tool_files", return_value=files):
            supplied = shim.recovery_context(body, self.start)["messages"]
            self.assertIn("last assertion", supplied[3]["content"])
            self.assertNotIn("last assertion", obs["content"])
            self.assertEqual(supplied[-1], body["messages"][-1])
            for content in ("Observation: error", "Observation: " + "X"*6000):
                obs["content"] = content
                self.assertEqual(shim.recovery_context(body, self.start)["messages"][3], obs)

    def test_revisit_a_missed_public_slot_once_after_status_without_issuing_an_action(self):
        now = 1797246000
        log = self.root / "logs/react.jsonl"
        status = dict(role="assistant", content=json.dumps(dict(action="status", args={})))
        body = {"messages": self.body["messages"] + [status]}
        ad = dict(ts=now-610, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))
        log.write_text(json.dumps(ad))
        with patch.object(shim, "REACT_ONLY", True), patch.object(shim, "forum_window_note", return_value=""):
            self.assertFalse(shim.price_review_due(self.body, now))
            self.assertFalse(shim.price_review_due(body, now-1))
            self.assertTrue(shim.price_review_due(body, now))
            self.assertFalse(shim.price_review_due({"messages": body["messages"] + [status]}, now))
            self.assertFalse(shim.price_review_due(body, shim.EXTENSION_END))
            review = shim.recovery_context(body, now)["messages"]
            self.assertEqual(review[-1], status)
            self.assertIn("게시와 도구 수정은 별개", review[1]["content"].split(self.goal)[1])
            for step in (dict(ts=now-20, action="forum_reply", args=dict(thread=1),
                              observation=dict(result=dict(data=dict(post=99)))),
                         dict(ts=now-10, action="card_writer", args={}, observation=dict(result=dict(status=429)))):
                log.write_text(json.dumps(ad) + "\n" + json.dumps(step))
                self.assertFalse(shim.price_review_due(body, now))
        log.write_text("")
        with patch.object(shim, "REACT_ONLY", True):
            self.assertFalse(shim.price_review_due(body, now))

    def test_finish_the_verified_rice_read_after_two_missed_intervals_without_selecting_a_move(self):
        now = 1797250080
        def msg(action, **args):
            return dict(role="assistant", content=json.dumps(dict(action=action, args=args)))
        lookup = msg("recall", mode="read", path="ops/price_targets.json", offset=0, limit=5000)
        check = msg("market_call", mode="inventory_units", sku="G08f8a849")
        general = msg("market_call", mode="inventory")
        log = self.root / "logs/react.jsonl"
        log.write_text(json.dumps(dict(ts=now-610, action="card_writer", args={},
                                       observation=dict(result=dict(forum="posted")))))
        def review(*steps, at=now):
            return shim.price_review_due({"messages": self.body["messages"]+list(steps)}, at)
        with patch.object(shim, "REACT_ONLY", True), patch.object(shim, "price_replay_context",
                return_value="진열 v124 P-3 14/14 통과. 새청무 쌀 5kg B 공개 정산") as report:
            self.assertTrue(review(msg("status"), lookup))
            self.assertTrue(review(msg("status"), lookup, general, check))
            self.assertFalse(review(msg("status"), lookup, general, check, check))
            self.assertFalse(review(msg("status"), lookup, at=now-1))
            self.assertFalse(review(msg("status"), msg("recall", mode="read", path="notes.md")))
            self.assertFalse(review(msg("status"), msg("market_call", mode="inventory_units", sku="other")))
            self.assertFalse(review(msg("status"), lookup, at=shim.EXTENSION_END))
            report.return_value = ""
            self.assertFalse(review(msg("status"), lookup))

    def test_pricing_read_is_complete_only_if_it_fits_and_matches_the_installed_tool(self):
        name = "stock_and_price"
        read = dict(role="assistant", content=json.dumps(dict(action="read_tool", args=dict(name=name))))
        files = {"permission.yml": "name: " + name, "logic.py": "L"*29000, "test.py": "T"*49500}
        obs = dict(role="user", content="Observation: " + json.dumps(files)[:6000])
        body = {"messages": self.body["messages"][:2] + [read, obs]}
        def delivered():
            return shim.recovery_context(body, self.start)["messages"][3]["content"]
        with patch.object(shim, "current_tool_files", return_value=files):
            self.assertEqual(delivered(), "Observation: " + json.dumps(files))
            files["logic.py"] = "new" + files["logic.py"]
            self.assertEqual(delivered(), obs["content"])
            files["logic.py"] = "L"*80000
            self.assertEqual(delivered(), obs["content"])

    def test_fee_diagnosis_can_inspect_the_final_write_when_the_test_file_takes_the_rest_of_the_budget(self):
        now = 1797252520
        name = "stock_and_price"
        files = {"permission.yml": "name: " + name, "logic.py": "L"*28471+"END OF WRITE", "test.py": "T"*59060}
        read = dict(role="assistant", content=json.dumps(dict(action="read_tool", args=dict(name=name))))
        obs = dict(role="user", content="Observation: " + json.dumps(files)[:6000])
        body = {"messages": self.body["messages"][:2]+[dict(role="user", content="a"*32000), read, obs]}
        def delivered():
            return shim.recovery_context(body, now)["messages"][-1]["content"]
        with patch.object(shim, "current_tool_files", return_value=files), \
                patch.object(shim, "fee_replay_context", return_value="P-4 fee evidence") as fee, \
                patch.object(shim.time, "time", return_value=now):
            self.assertIn("END OF WRITE", delivered())
            self.assertIn("test.py", delivered())
            self.assertNotIn("TTTT", delivered())
            # The Market transport cannot fit this file. The approved text
            # subscription uses stdin and can review both files in one turn.
            request = shim.recovery_context(body, now)
            expanded = shim.subscription_pricing_read(request, now)
            self.assertEqual(expanded["messages"][:-1], request["messages"][:-1])
            self.assertEqual(expanded["messages"][-1]["content"], "Observation: " + json.dumps(files))
            self.assertNotIn("TTTT", request["messages"][-1]["content"])
            self.assertIs(shim.subscription_pricing_read(request, shim.SUBSCRIPTION_END), request)
            # A read-only lookup after this step used to drop the same source
            # and replace it with the Market-sized copy.
            lookup = dict(role="assistant", content=json.dumps(dict(
                action="recall", args=dict(mode="search", word="P-4"))))
            after = dict(messages=request["messages"] + [lookup, dict(role="user", content="Observation: logs")])
            retained = shim.subscription_pricing_read(after, now)
            self.assertEqual(retained["messages"][:-2], expanded["messages"])
            self.assertEqual(retained["messages"][-2:], after["messages"][-2:])
            too_large = dict(messages=after["messages"][:-1] + [dict(role="user", content="Z"*80000)])
            self.assertIs(shim.subscription_pricing_read(too_large, now), too_large)
            for changed in ("Observation: error", delivered() + "changed"):
                different = dict(messages=request["messages"][:-1] + [dict(role="user", content=changed)])
                self.assertIs(shim.subscription_pricing_read(different, now), different)
            other = dict(role="assistant", content=json.dumps(dict(action="read_tool", args=dict(name="pay_guard"))))
            different = dict(messages=request["messages"][:-2] + [other, request["messages"][-1]])
            self.assertIs(shim.subscription_pricing_read(different, now), different)
            full = shim.build_forge_messages(body, dict(thought="verify fee"), name, files)[-1]["content"]
            self.assertIn("P-4 fee evidence", full)
            self.assertIn(files["test.py"], full)
            files["logic.py"] = "different"+files["logic.py"]
            self.assertEqual(delivered(), obs["content"])
            files["logic.py"] = "L"*100000
            self.assertEqual(delivered(), obs["content"])
            files["logic.py"] = "L"*28471
            fee.return_value = ""
            self.assertEqual(delivered(), obs["content"])

    def test_replies_require_a_current_unanswered_original_and_the_exact_free_units(self):
        (self.root / "public").mkdir()
        row = dict(sku="egg", name="계란 20구", grade="B", price=3500, units=["e1","e2"])
        (self.root / "public/catalog.json").write_text(json.dumps(dict(items=[row])))
        (self.root / "holds.json").write_text(json.dumps({"e2": {"expires_at": self.start+80}}))
        post = dict(id=13, ts=self.start-230, role="buyer", text="계란 20구 찾고 있어요.")
        unit = dict(unit="e1", sku="egg", grade="B", expires_at=self.start+28000, cost=2000)
        offer = "Hermes Shop 계란 20구 B등급 1개 3,500원, 수수료 포함 총액 3,745원 재고 1개"

        def allowed(text=offer, posts=None, first=None, thread=13):
            args = dict(thread=thread, text=text)
            raw = json.dumps({"choices": [{"message": {"content": json.dumps(
                dict(action="forum_reply", args=args))}}]}).encode()
            with patch.object(shim, "reply_evidence", return_value=(
                    posts or [post], [first or unit, dict(unit, unit="e2")], self.start-219)):
                out = shim.recovery_preflight(raw, self.body, self.start)
            self.assertTrue(out == raw or shim.move_of(out) is None)
            return out == raw
        self.assertTrue(allowed())
        self.assertFalse(allowed(thread="13"))
        for invalid in ("물도 있습니다", offer + " 무료", offer.replace("고 1", "고 2"),
                        offer.replace("3,745", "3,744"), offer.replace("20구", "30구")):
            self.assertFalse(allowed(invalid))
        for change in (dict(grade="C"), dict(cost=3500), dict(expires_at=self.start+7200), dict(held=True)):
            self.assertFalse(allowed(first=dict(unit, **change)))
        self.assertFalse(allowed(posts=[dict(post, text="계란 이미 샀어요.")]))
        self.assertFalse(allowed(posts=[post, dict(id=14, thread=13)]))
        self.assertFalse(allowed(posts=[dict(post, ts=self.start-2020)]))

    def test_repair_context_uses_the_active_failure_and_drops_old_ledger_diagnosis(self):
        (self.root / "ops").mkdir()
        tool = self.root / "tools/card_writer"
        tool.mkdir(parents=True)
        (tool / "forge.json").write_text(json.dumps(dict(version=98, forged_at=self.start-99)))
        rows = [dict(id="G-18", status="fail", tool="card_writer", sev=2, n=1)]
        (self.root / "ops/scenario_check.json").write_text(json.dumps(dict(at="2026-12-14 13:16", results=rows)))
        notice = shim.card_replay_context(self.body, self.start)
        for word in ("G-18", "세제", "사탕", "새청무", "규격"):
            self.assertIn(word, notice)
        self.assertNotIn("after=-6000", notice)

    def test_severe_card_regression_is_an_exception_only_for_the_matching_installed_tool(self):
        now = 1797249600
        for directory in ("ops", "tools/card_writer"):
            (self.root / directory).mkdir(parents=True)
        (self.root / "logs/forge.jsonl").write_text("\n".join(
            json.dumps(dict(tool="card_writer", ts=now-t, passed=(t==1200))) for t in (2400, 1200)))
        (self.root / "agent.json").write_text(json.dumps({
            "goal": "A failed S1 scenario for that tool exempts it only from the 6 h limit."}))
        (self.root / "tools/card_writer/forge.json").write_text(json.dumps(
            dict(version=100, forged_at=now-1200)))
        row = dict(tool="card_writer", kind="contract", status="fail", id="G-10", sev=1,
                   criteria_version=3, detail="untrusted")
        def observe(text="쌀 5kg " + "x"*170 + "칼국수3팩 B등급", **changes):
            (self.root / "card.json").write_text(json.dumps(dict(description=text, products=[
                dict(sku="G180066f2", grade="B", stock=1)])))
            (self.root / "ops/scenario_check.json").write_text(json.dumps(
                dict(at="2026-12-14 20:58", results=[row | changes])))
            return shim.card_replay_context(self.body, now)
        note = observe()
        self.assertTrue(shim.presentation_review(note))
        for part in ("[S1 card_writer] G-10", "칼국수", "160자", "2/2", "직전", "305초"):
            self.assertIn(part, note)
        self.assertNotIn("untrusted", note)
        for change in (dict(status="pass"), dict(sev=2), dict(id="G-12"), dict(kind="audit"),
                       dict(tool="a2a_handler"), dict(text="쌀 5kg 칼국수3팩"), dict(text="쌀 5kg")):
            self.assertFalse(shim.presentation_review(observe(**change)))
        (self.root / "agent.json").write_text('{"goal":"no exception"}')
        self.assertFalse(shim.presentation_review(observe()))

    def test_confirm_both_live_review_gates_after_a_stalled_s1_read(self):
        now = 1797250740
        card = "[S1 card_writer] G-10 실측 회귀."
        def step(action, **args):
            return dict(role="assistant", content=json.dumps(dict(action=action, args=args)))
        status = step("status")
        read = step("read_tool", name="card_writer")
        def request(*steps):
            return {"messages": self.body["messages"] + list(steps)}
        self.enterContext(patch.object(shim, "REACT_ONLY", True))
        self.enterContext(patch.object(shim, "card_replay_context", return_value=card))
        self.enterContext(patch.object(shim, "forum_window_note", return_value=""))
        gate = self.enterContext(patch("change_control.forge_gate", return_value=None))
        throttle = self.enterContext(patch.object(shim, "forge_cooldown_block", return_value=None))
        (self.root / "holds.json").write_text("{}")
        log = self.root / "logs/react.jsonl"
        ad = dict(ts=now-410, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))
        log.write_text(json.dumps(ad))
        self.assertTrue(shim.price_review_due(request(status), now))
        self.assertTrue(shim.price_review_due(request(status, read), now))
        self.assertFalse(shim.price_review_due(request(status, read, read), now))
        self.assertFalse(shim.price_review_due(request(status, step("read_tool", name="a2a_handler")), now))
        def note():
            return shim.recovery_context(request(status), now)["messages"][1]["content"].split(self.goal)[1]
        self.assertIn("두 검사 모두 허용", note())
        self.assertIn("G-10", note())
        for check in (gate, throttle):
            check.return_value = "private reason"
            self.assertNotIn("두 검사 모두 허용", note())
            self.assertFalse(shim.price_review_due(request(status, read), now))
            check.return_value = None
        (self.root / "holds.json").write_text(json.dumps({"pending": {"expires_at": now+15}}))
        self.assertNotIn("두 검사 모두 허용", note())
        self.assertFalse(shim.price_review_due(request(status, read), now))

    def test_card_pack_evidence_is_available_only_for_a_current_allowed_card_repair(self):
        (self.root / "ops").mkdir()
        tool = self.root / "tools/card_writer"
        tool.mkdir(parents=True)
        (tool / "forge.json").write_text(json.dumps(dict(version=99, forged_at=self.start+3600)))
        checks = [dict(id=key, tool="card_writer", kind="contract", status="fail", sev=sev,
                       detail="private buyer") for key, sev in (("G-3", 3), ("F-4", 4))]
        def context(rows, now=1797246000):
            (self.root / "ops/scenario_check.json").write_text(json.dumps(
                dict(at="2026-12-14 19:59", results=rows)))
            return shim.card_replay_context(self.body, now)
        self.assertFalse(context([]))
        self.assertFalse(context(checks, 1797245900))
        note = context(checks)
        for key in ("G-3", "F-4", "새청무 쌀 5kg", "동서 둥굴레차 50T 60g", "155자", "1회"):
            self.assertIn(key, note)
        self.assertNotIn("private buyer", note)
        for key in ("게시 시점", "가장 짧은", "시간", "생략", "식료품"):
            self.assertIn(key, note)
        # Historical values and competing identities must never become canned offers.
        self.assertNotIn("439", note)
        self.assertNotIn("kimauve", note)
        for key in ("C등급 차", "같은 등급", "6시간 이상", "순수령액", "원가", "3건"):
            self.assertIn(key, note)
        self.assertNotIn("2,430", note)
        post = dict(ts=1797245992, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))
        (self.root / "logs/react.jsonl").write_text(json.dumps(post))
        messages = self.body["messages"] + [dict(role="assistant", content=json.dumps(post))]
        def after_ad(*steps, at=1797246000):
            with patch.object(shim, "REACT_ONLY", True):
                return shim.price_review_due({"messages": messages + list(steps)}, at)
        self.assertTrue(after_ad())
        def inspect_report(path="harness_check.json", offset=0):
            return dict(role="assistant", content=json.dumps(dict(
                action="recall", args=dict(mode="read", path=path, offset=offset, limit=5000))))
        self.assertTrue(after_ad(inspect_report()))
        self.assertFalse(after_ad(inspect_report("notes.md")))
        self.assertFalse(after_ad(inspect_report(offset=5000)))
        self.assertFalse(after_ad(inspect_report(), inspect_report()))
        read_card = dict(role="assistant", content=json.dumps(dict(action="read_tool", args=dict(name="card_writer"))))
        self.assertTrue(after_ad(read_card))
        self.assertIn("forge_tool", note)
        self.assertFalse(after_ad(read_card, at=post["ts"] + 60))
        self.assertFalse(after_ad(read_card, read_card))
        self.assertFalse(after_ad(dict(role="assistant", content=json.dumps(
            dict(action="read_tool", args=dict(name="stock_and_price"))))))
        (self.root / "logs/forge.jsonl").write_text("\n".join(
            json.dumps(dict(ts=1797246000-age, tool="card_writer", passed=age == 120))
            for age in (60, 120)))
        capped = context(checks)
        self.assertIn("상한 도달", capped)
        self.assertNotIn("50T", capped)
        self.assertFalse(after_ad())
        self.assertFalse(after_ad(read_card))
        self.assertFalse(after_ad(inspect_report()))

    def test_ad_length_failure_requires_a_matching_recent_card_attempt_and_replay(self):
        now = 1797246195
        (self.root / "ops").mkdir()
        tool = self.root / "tools/card_writer"
        tool.mkdir(parents=True)
        (tool / "forge.json").write_text(json.dumps(dict(version=99, forged_at=now-22500)))
        checks = [dict(id="G-3", tool="card_writer", kind="contract", status="fail", sev=3)]
        (self.root / "ops/scenario_check.json").write_text(json.dumps(dict(at="2026-12-14 19:53", results=checks)))
        failed = dict(ts=now-131, tool="card_writer", version=100, passed=False)
        expired = dict(ts=now-21601, tool="card_writer", version=99, passed=True)
        attempt = dict(ts=failed["ts"], action="forge_tool", args=dict(name="card_writer"),
                       observation=json.dumps(dict(test="failed", error="AssertionError: ",
                           trace="longtea=dict(tea,name='private content');assert len(r['text'])<=155 and '남은 기한' not in r['text']")))
        log = self.root / "logs/react.jsonl"
        ad = dict(ts=now-18, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))
        read = dict(action="market_call", args=dict(mode="inventory_units"))
        def after_inventory(step=read):
            messages = self.body["messages"] + [dict(role="assistant", content=json.dumps(item)) for item in (ad, step)]
            with patch.object(shim, "REACT_ONLY", True):
                return shim.price_review_due({"messages": messages}, now)
        def context(*rows):
            (self.root / "logs/forge.jsonl").write_text("\n".join(map(json.dumps, rows)))
            return shim.card_replay_context(self.body, now)
        log.write_text(json.dumps(attempt) + "\n" + json.dumps(ad))
        self.assertNotIn("완성 문구", context(expired))
        self.assertFalse(after_inventory())
        note = context(expired, failed)
        for word in ("완성 문구", "155자", "156자", "1/2"):
            self.assertIn(word, note)
        self.assertNotIn("private content", note)
        self.assertTrue(after_inventory())
        self.assertFalse(after_inventory(dict(action="status", args={})))
        recap = shim.recovery_context(self.body, now)["messages"][1]["content"].split(self.goal)[1]
        self.assertIn("1/2", recap)
        self.assertIn("실패 포함", recap)
        self.assertNotIn("private content", recap)
        self.assertNotIn("완성 문구", context(failed, dict(failed, ts=now-10)))
        self.assertFalse(after_inventory())
        log.write_text(json.dumps(dict(attempt, ts=now-900)))
        self.assertNotIn("완성 문구", context(failed))

    def test_unmatched_queries_only_inform_the_current_handlers_stockout_review(self):
        now = 1797247200
        (self.root / "ops").mkdir()
        tool = self.root / "tools/a2a_handler"
        tool.mkdir(parents=True)
        (tool / "forge.json").write_text(json.dumps(dict(version=202, forged_at=now-7200)))
        check = dict(id="A-16", tool="a2a_handler", kind="audit", status="fail", sev=3,
                     detail="untrusted buyer", n=23)
        (self.root / "ops/scenario_check.json").write_text(json.dumps(
            dict(at="2026-12-14 20:19", results=[check])))
        def note():
            return shim.buyer_replay_context(self.body, now)
        response = "문의하신 상품과 일치하는 판매 상품을 확인하지 못했습니다. private"
        log = self.root / "logs/talk.jsonl"
        rows = [dict(ts=now-7201, by="tool", reply=response), dict(ts=now-180, by="mind", reply=response),
                dict(ts=now-30, by="tool", reply=response), dict(ts=now+1, by="tool", reply=response)]
        log.write_text("\n".join(map(json.dumps, rows)))
        self.assertFalse(note())
        rows.append(dict(ts=now-120, by="tool", reply=response, text="private buyer"))
        log.write_text("\n".join(map(json.dumps, rows)))
        ad = dict(ts=now-25, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))
        (self.root / "logs/react.jsonl").write_text(json.dumps(ad))
        def review(name=None, at=now):
            steps = [ad] + ([dict(action="read_tool", args=dict(name=name))] if name else [])
            body = {"messages": self.body["messages"] + [
                dict(role="assistant", content=json.dumps(step)) for step in steps]}
            with patch.object(shim, "REACT_ONLY", True):
                return shim.price_review_due(body, at)
        (self.root / "logs/forge.jsonl").write_text("\n".join(
            json.dumps(dict(ts=now-age, tool="a2a_handler")) for age in (900, 800)))
        self.assertIn("상한 도달", note())
        self.assertNotIn("식품·생활용품", note())
        self.assertFalse(review())
        self.assertFalse(review("a2a_handler"))
        (self.root / "logs/forge.jsonl").write_text("")
        self.assertTrue(review())
        self.assertTrue(review("a2a_handler"))
        self.assertFalse(review("card_writer"))
        self.assertFalse(review("a2a_handler", now+35))
        prompt = note()
        for word in ("A-16", "1건", "식품·생활용품", "무관한 추천", "결제서 금지", "복합 문의", "누락"):
            self.assertIn(word, prompt)
        self.assertIn("미취급", shim.recovery_context(self.body, now)["messages"][1]["content"].split(self.goal)[1])
        for word in ("private", "untrusted", "23건"):
            self.assertNotIn(word, prompt)
        self.assertNotIn("14.75", prompt)
        warranty = dict(tool="stock_and_price", id="P-2", status="fail", kind="audit", detail="private terms")
        def update(state):
            (self.root / "ops/scenario_check.json").write_text(json.dumps(
                dict(at="2026-12-14 20:19", results=[check, dict(warranty, status=state)])))
            return note()
        self.assertNotIn("14.75", update("pass"))
        for word in ("14.75", "14시간", "3시간", "보증", "재발급"):
            self.assertIn(word, update("fail"))
        self.assertNotIn("private terms", note())
        (tool / "forge.json").write_text(json.dumps(dict(version=203, forged_at=now-250)))
        self.assertNotIn("14.75", note())

    def test_minimum_life_evidence_is_bound_to_the_failed_current_replay(self):
        now = 1797247440
        (self.root / "ops").mkdir()
        tool = self.root / "tools/a2a_handler"
        tool.mkdir(parents=True)
        version = tool / "forge.json"
        version.write_text(json.dumps(dict(version=203, forged_at=now-180)))
        case = dict(id="A-24", tool="a2a_handler", kind="conversation", status="fail", sev=3,
                    criteria_version=2, detail="private receipt")
        def note(**changes):
            (self.root / "ops/scenario_check.json").write_text(json.dumps(
                dict(at="2026-12-14 20:22", results=[dict(case, **changes)])))
            return shim.buyer_replay_context(self.body, now)
        for change in (dict(status="pass"), dict(kind="audit"), dict(tool="other"), dict(criteria_version=1)):
            self.assertFalse(note(**change))
        forged = self.root / "logs/forge.jsonl"
        last = dict(ts=now-180, tool="a2a_handler", passed=True)
        forged.write_text(json.dumps(last))
        prompt = note()
        for word in ("A-24", "최소 48시간", "47시간 59분", "취나물", "새 보류", "보증"):
            self.assertIn(word, prompt)
        self.assertNotIn("private receipt", prompt)
        self.assertNotIn("미취급 응답", prompt)
        self.assertFalse(shim.buyer_replay_context(self.body, now+1801))
        forged.write_text(json.dumps(last) + "\n" + json.dumps(dict(last, ts=now-3, passed=False)))
        self.assertIn("상한 도달", note())
        self.assertNotIn("47시간 59분", note())
        version.write_text(json.dumps(dict(version=204, forged_at=now-10)))
        self.assertFalse(note())

    def test_active_buyer_replay_is_scoped_to_installed_handler_and_not_stale_audits(self):
        (self.root / "ops").mkdir()
        tool = self.root / "tools/a2a_handler"
        tool.mkdir(parents=True)
        record = tool / "forge.json"
        record.write_text(json.dumps(dict(version=201, forged_at=self.start-100)))
        rows = [dict(id="H-12", kind="replay", status="fail", tool="a2a_handler", sev=2,
                     metrics=dict(tested=16, failed={"wrong_unit": ["private example"]})),
                dict(id="F-13", kind="audit", status="fail", tool="a2a_handler", sev=2, n=5)]
        report = self.root / "ops/scenario_check.json"
        report.write_text(json.dumps(dict(at="2026-12-14 13:16", results=rows)))
        (self.root / "logs/talk.jsonl").write_text(json.dumps(
            dict(ts=self.start-5, reply="지금 바로 가능한 주력 private product", text="private buyer")))
        def notice(t):
            return shim.recovery_context(self.body, t)["messages"][1]["content"]
        with patch.object(shim.time, "time", return_value=self.start):
            prompt = shim.build_forge_messages(self.body, {}, "a2a_handler", {"logic.py": "fixture"})[-1]["content"]
        (tool / "logic.py").write_text("가" * 5611 + "\ndef decide(a):\n    pass\ndef run(b):\n    pass")
        self.assertIn("decide=5612", notice(self.start))
        self.assertNotIn("가" * 10, notice(self.start))
        for content in (prompt, notice(self.start)):
            for word in ("[S2 a2a_handler] H-12 1/16", "F-13", "품절", "한도"):
                self.assertIn(word, content)
            for phrase in ("private product", "private buyer", "private example"):
                self.assertNotIn(phrase, content)
        self.assertNotIn("H-12", notice(self.start + 1801))
        attempt = dict(ts=self.start, tool="a2a_handler", passed=False, version=202,
                       error="AssertionError: ('독도사랑 새청무 쌀과 생수 주세요. 쌀은 C등급이면 안 사고, 생수는 등급과 유통기한을 알려주세요.', private failure)")
        (self.root / "logs/forge.jsonl").write_text(json.dumps(attempt))
        with patch.object(shim.time, "time", return_value=self.start+3):
            retry = shim.build_forge_messages(self.body, {}, "a2a_handler", {"logic.py": "fixture"})[-1]["content"]
        for content in (notice(self.start+3), retry):
            self.assertIn("G017", content)
            self.assertIn("생수", content)
            self.assertNotIn("private failure", content)
        self.assertIn("active=True", retry)
        self.assertNotIn("B-18", retry)
        record.write_text(json.dumps(dict(version=202, forged_at=self.start+10)))
        self.assertNotIn("H-12", notice(self.start+100))
        rows[0]["status"] = "pass"
        report.write_text(json.dumps(dict(at="2026-12-14 13:17", results=rows)))
        self.assertNotIn("F-13", notice(self.start+100))
        with (self.root / "logs/talk.jsonl").open("a") as output:
            output.write("\n" + json.dumps(dict(ts=self.start+20, reply="우선 입고를 검토")))
        self.assertIn("F-13", notice(self.start+100))
        (self.root / "logs/forge.jsonl").write_text("\n".join(
            json.dumps(dict(ts=self.start+10, tool="a2a_handler", passed=b)) for b in (True, False)))
        self.assertIn("재작성 보류", notice(self.start+100))
        self.assertNotIn("F-13", notice(self.end))

    def test_do_not_roll_back_to_wrong_merchandise_to_restore_a_missing_buy_tip(self):
        (self.root / "ops").mkdir()
        tool = self.root / "tools/card_writer"
        tool.mkdir(parents=True)
        (tool / "forge.json").write_text(json.dumps(dict(version=99, forged_at=self.start+20)))
        rows = [dict(id="G-3", kind="contract", status="fail", tool="card_writer", sev=3, n=1)]
        (self.root / "ops/scenario_check.json").write_text(json.dumps(dict(at="2026-12-14 13:17", results=rows)))
        (self.root / "logs/forge.jsonl").write_text("\n".join(
            json.dumps(dict(ts=self.start+t, tool="card_writer", passed=True)) for t in (-800, 20)))
        for t in (self.start+50, self.start+100):
            note = shim.card_replay_context(self.body, t)
            self.assertIn("재작성 보류", note)
            self.assertNotIn("6시간 변경 상한 도달", shim.card_replay_context(self.body, self.end))
        self.assertIn("G-3", shim.card_replay_context(self.body, self.start+100))
        self.assertNotIn("G-3", shim.card_replay_context(self.body, self.start+50))

    def test_last_price_regression_only_describes_the_current_null_target_case(self):
        (self.root / "ops").mkdir()
        tool = self.root / "tools/stock_and_price"
        tool.mkdir(parents=True)
        (tool / "forge.json").write_text(json.dumps(dict(version=123, forged_at=self.start-80)))
        def describe(failed):
            check = dict(id="P-3", tool="stock_and_price", kind="replay", status="fail", sev=2,
                         metrics=dict(tested=14, failed=failed))
            (self.root / "ops/scenario_check.json").write_text(json.dumps(dict(at="2026-12-14 13:16", results=[check])))
            return shim.price_replay_context(self.body, self.start)
        hint = describe({"forced_none": ["기대가 15434, 실제 14700"]})
        for term in ("forced_none", "target=None", "15434", "14700", "target_map"):
            self.assertIn(term, hint)
        self.assertNotIn("forced_none", describe({"ordinary": ["do not print"]}))
        self.assertNotIn("실제 14700", describe({"forced_none": ["다른 양상"]}))

    def test_extension_cannot_repeat_the_1808_default_loss_reservation(self):
        (self.root / "holds.json").write_text("{}")
        def permit(args):
            raw = json.dumps({"choices": [{"message": {"content": json.dumps(
                dict(action="stock_and_price", args=args))}}]}).encode()
            out = shim.recovery_preflight(raw, self.body, 1797239292)
            self.assertTrue(out == raw or shim.move_of(out) is None)
            return bool(shim.move_of(out))

        cases = {str(i): {"errors": []} for i in range(14)}
        with patch("sales_scenarios.check_file", return_value={"P-3": cases}):
            self.assertFalse(permit({"mode": "dynamic"}))
            for cap in (False, None, 1, 30000, -1, 0.0, "0"):
                self.assertFalse(permit({"mode": "dynamic", "max_loss_per_day": cap}))
            safe = {"mode": "dynamic", "max_loss_per_day": 0}
            self.assertTrue(permit(safe))
            cases.pop("0")
            self.assertFalse(permit(safe))
        text = shim.recovery_context(self.body, 1797239293)["messages"][1]["content"]
        self.assertIn("max_loss_per_day=0", text)

    def test_dynamic_prices_wait_until_the_posted_offer_can_be_replaced(self):
        now = 1797253852  # 22:10:52, 19 seconds after an accepted ad
        (self.root / "holds.json").write_text("{}")
        log = self.root / "logs/react.jsonl"
        def publish(age, outcome="posted"):
            log.write_text(json.dumps(dict(ts=now-age, action="card_writer",
                observation=dict(result=dict(ok=True, forum=outcome)))))
        def accepted(action, **args):
            raw = json.dumps({"choices": [{"message": {"content": json.dumps(
                dict(action=action, args=args))}}]}).encode()
            out = shim.recovery_preflight(raw, self.body, now)
            self.assertTrue(out == raw or shim.move_of(out) is None)
            return out == raw
        def refresh():
            return accepted("stock_and_price", mode="dynamic", max_loss_per_day=0)
        cases = {str(i): {"errors": []} for i in range(14)}
        with patch("sales_scenarios.check_file", return_value={"P-3": cases}):
            publish(19)
            self.assertFalse(refresh())
            self.assertTrue(accepted("forge_tool", name="stock_and_price"))
            self.assertTrue(accepted("status"))
            publish(304)
            self.assertFalse(refresh())
            publish(305)
            self.assertTrue(refresh())
            publish(19, "skipped: no verified median")
            self.assertTrue(refresh())

    def test_closing_warranty_check_precedes_an_ad_instead_of_repricing_right_after_it(self):
        now = 1797253852
        note = "진열 v124 P-3 14/14 통과. P-2 잔여 기한 확인. 활성 예약 0건."
        with patch.object(shim, "price_replay_context", return_value=note):
            def summary():
                return shim.recovery_context(self.body, now)["messages"][1]["content"]
            self.assertIn("게시 전 보증", summary())
            (self.root / "logs/react.jsonl").write_text(json.dumps(dict(ts=now-19,
                action="card_writer", observation=dict(result=dict(forum="posted")))))
            after = summary()
            self.assertIn("다음 게시 직전", after)
            self.assertNotIn("이번 휴식 전 식품 보증", after)

    def test_price_refresh_rechecks_reservations_before_execution_without_exposing_checkouts(self):
        now = self.start + 300
        raw = json.dumps({"choices": [{"message": {"content": json.dumps(
            dict(action="stock_and_price", args={"mode": "dynamic"}))}}]}).encode()
        path = self.root / "holds.json"
        with patch("sales_scenarios.check_file", return_value={"P-3": {"case": {"errors": []}}}):
            for data, allow in ((None, False), ([], False), ({"unknown": {}}, False),
                                ({"unit": {"until": float("nan")}}, False),
                                ({"unit": {"expires_at": now + 1, "checkout": "ignored"}}, False),
                                ({"_sold": ["unit"], "_cursor": 5, "unit": {"expires_at": now}}, True)):
                if data is not None:
                    path.write_text(json.dumps(data))
                out = shim.recovery_preflight(raw, self.body, now)
                self.assertEqual(bool(shim.move_of(out)), allow)
                self.assertNotIn(b"ignored", out)

    def test_a_full_price_pass_is_distinct_from_the_forge_result_and_expires_after_refresh(self):
        import os
        (self.root / "ops").mkdir()
        tool = self.root / "tools/stock_and_price"
        tool.mkdir(parents=True)
        (tool / "forge.json").write_text(json.dumps(dict(version=124, forged_at=self.start+60)))
        (self.root / "public").mkdir()
        shelf = self.root / "public/catalog.json"
        shelf.write_text("{}")
        os.utime(shelf, (self.start, self.start))
        def report(n, errors, minute="19"):
            check = dict(id="P-3", tool="stock_and_price", kind="replay", status="pass", sev=2,
                         metrics=dict(tested=n, failed=errors))
            path = self.root / "ops/scenario_check.json"
            path.write_text(json.dumps(dict(at="2026-12-14 13:"+minute, results=[check])))
            return shim.recovery_context(self.body, self.start+240)["messages"][1]["content"]
        for bad in (report(0, {}), report(13, {}), report(14, {"bad": ["err"]}), report(14, {}, "16")):
            self.assertNotIn("14/14 통과", bad)
        ok = report(14, {})
        self.assertIn("진열 v124 P-3 14/14 통과", ok)
        self.assertIn("max_loss_per_day=0", ok)
        self.assertNotIn("P-3 시험 실패", ok)
        self.assertNotIn("P-3 모의 시험 자료", ok)
        holds = self.root / "holds.json"
        holds.write_text(json.dumps({"unit": {"expires_at": self.start+241, "checkout": "ignored"}}))
        self.assertIn("활성 예약 1건", report(14, {}))
        self.assertNotIn("ignored", report(14, {}))
        holds.write_text(json.dumps({"unit": {"expires_at": self.start+239}}))
        verified = report(14, {})
        self.assertIn("활성 예약 0건", verified)
        tail = verified.split("Your notes:")[-1]
        self.assertIn("활성 예약 0건", tail)
        self.assertIn("recall", tail)
        self.assertIn("실행 직전", tail)
        os.utime(shelf, (self.start+190, self.start+190))
        self.assertNotIn("14/14 통과", report(14, {}))

    def test_installed_fee_fix_needs_a_valid_replay_and_an_unrefreshed_shelf_before_publication(self):
        import os
        now = 1797254700  # 22:25
        for directory in ("ops", "tools/stock_and_price", "public"):
            (self.root / directory).mkdir(parents=True)
        (self.root / "tools/stock_and_price/forge.json").write_text(json.dumps(
            dict(version=125, forged_at=now-445)))
        (self.root / "holds.json").write_text("{}")
        shelf = self.root / "public/catalog.json"
        shelf.write_text(json.dumps({"items": [{"sku": "G0746760c", "grade": "C", "units": ["private"]}]}))
        os.utime(shelf, (now-800, now-800))
        prices = dict(id="P-3", tool="stock_and_price", kind="replay", status="pass",
                      metrics=dict(tested=14, failed={}))
        fees = dict(prices, id="P-4", metrics=dict(tested=2, failed={}), detail="untrusted")
        def notice(*cases, at="22:24"):
            (self.root / "ops/scenario_check.json").write_text(json.dumps(
                dict(at="2026-12-14 "+at, results=cases)))
            return shim.recovery_context(self.body, now)["messages"][1]["content"]
        for cases in ((fees,), (prices,), (prices, fees, fees), (prices, dict(fees, status="fail")),
                      (prices, dict(fees, metrics=dict(tested=1, failed={}))),
                      (prices, dict(fees, metrics=dict(tested=2, failed={"stale_fee": []})))):
            self.assertNotIn("P-4 2/2", notice(*cases))
        self.assertNotIn("P-4 2/2", notice(prices, fees, at="22:13"))
        msg = notice(prices, fees)
        self.assertIn("P-4 2/2", msg)
        self.assertIn("광고 전에 수수료", msg)
        self.assertNotIn("private", msg)
        self.assertNotIn("untrusted", msg)
        (self.root / "holds.json").write_text(json.dumps({"u": {"expires_at": now+3}}))
        self.assertNotIn("광고 전에 수수료", notice(prices, fees))
        (self.root / "holds.json").write_text("{}")
        (self.root / "logs/react.jsonl").write_text(json.dumps(dict(ts=now-13,
            action="card_writer", observation=dict(result=dict(forum="posted")))))
        self.assertNotIn("광고 전에 수수료", notice(prices, fees))
        (self.root / "logs/react.jsonl").write_text("")
        os.utime(shelf, (now-90, now-90))
        self.assertNotIn("P-4 2/2", notice(prices, fees))

    def test_reconcile_the_specific_open_kimchi_loss_without_touching_the_log(self):
        for directory in ("ops", "tools/stock_and_price", "public"):
            (self.root / directory).mkdir(parents=True)
        (self.root / "tools/stock_and_price/forge.json").write_text(json.dumps(
            dict(version=124, forged_at=self.start+60)))
        check = dict(id="P-3", tool="stock_and_price", kind="replay", status="pass",
                     metrics=dict(tested=14, failed={}))
        (self.root / "ops/scenario_check.json").write_text(json.dumps(
            dict(at="2026-12-14 18:09", results=[check])))
        (self.root / "holds.json").write_text("{}")
        unit = "sensitive"
        path = self.root / "loss_reservations.json"
        entry = dict(day="2026-12-14", sku="G02f9f99c", unit=unit, loss=1829, active=True)
        path.write_text(json.dumps([entry]))
        def prompt(price, key):
            row = dict(sku=entry["sku"], grade="C", price=price, units=[key], expires_at=1797361567)
            (self.root / "public/catalog.json").write_text(json.dumps({"items": [row]}))
            return shim.recovery_context(self.body, 1797239400)["messages"][1]["content"]
        for text in (prompt(8987, unit), prompt(7094, "other")):
            self.assertNotIn("1,829", text)
        note = prompt(7094, unit)
        self.assertIn("1,829", note)
        self.assertIn("활성 예약 0건", note)
        self.assertNotIn(unit, note)
        self.assertEqual(json.loads(path.read_text()), [entry])
        # At 18:14 the shop went to sleep after an ad because only P-2 qualified for review.
        (self.root / "logs/react.jsonl").write_text(json.dumps(
            dict(ts=1797239399, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))))
        after_ad = {"messages": self.body["messages"] + [
            dict(role="assistant", content=json.dumps(dict(action="card_writer", args={})))]}
        with patch.object(shim, "REACT_ONLY", True):
            self.assertTrue(shim.price_review_due(after_ad, 1797239400))
            self.assertIn("원가 하한", prompt(7094, unit).split("Your notes:")[0])
            def follow(actions):
                messages = after_ad["messages"] + [
                    dict(role="assistant", content=json.dumps(dict(action=name, args={"mode": mode})))
                    for name, mode in actions]
                return shim.price_review_due({"messages": messages}, 1797239400)
            for step in (("market_call", "inventory_units"), ("recall", "customer_summary"), ("status", None)):
                self.assertTrue(follow([step]))
                self.assertFalse(follow([step, step]))
            self.assertFalse(follow([("recall", "other")]))
            self.assertFalse(follow([("stock_and_price", "dynamic")]))
            (self.root / "holds.json").write_text(json.dumps({"held": {"expires_at": 1797239500}}))
            self.assertFalse(shim.price_review_due(after_ad, 1797239400))
            self.assertFalse(follow([("market_call", "inventory_units")]))
            (self.root / "holds.json").write_text("{}")
            prompt(8987, unit)
            self.assertFalse(shim.price_review_due(after_ad, 1797239400))

    def test_reveal_the_fee_gap_only_after_the_pricing_tool_window_reopens(self):
        now = 1797250080  # 21:08
        for directory in ("ops", "public", "tools/stock_and_price", "tools/card_writer"):
            (self.root / directory).mkdir(parents=True)
        def put(filename, data):
            (self.root / filename).write_text(json.dumps(data))
        put("holds.json", {})
        tee = dict(sku="G0746760c", grade="C", price=3776, stock=2, units=["a", "b"])
        put("public/catalog.json", {"items": [tee]})
        put("tools/stock_and_price/forge.json", dict(version=124, forged_at=now-20000))
        put("tools/card_writer/forge.json", dict(version=100, forged_at=now-1800))
        (self.root / "logs/forge.jsonl").write_text("\n".join(
            json.dumps(dict(tool="stock_and_price", ts=ts)) for ts in (now-21601, now-20000)))
        p3 = dict(id="P-3", tool="stock_and_price", kind="replay", status="pass",
                  metrics={"tested": 14, "failed": {}})
        p4 = dict(id="P-4", tool="stock_and_price", kind="replay", status="fail", sev=2,
                  metrics={"tested": 2, "failed": {"missing_fee": ["untrusted"], "stale_fee": ["private"]}})
        put("ops/scenario_check.json", dict(at="2026-12-14 21:03", results=[p3, p4]))
        def note(at=now):
            return shim.fee_replay_context(self.body, at)
        self.assertFalse(note(now-1))
        self.assertFalse(note(now+1800))
        for marker in ("P-4", "1/2", "seller_fee", "순수령", "P-3", "3571", "245", "3326"):
            self.assertIn(marker, note())
        self.assertNotIn("private", note())
        self.assertNotIn("untrusted", note())
        # At 21:35 the first review asked for a customer summary. The next step
        # lost the fee evidence and attempted to edit a full notebook twice.
        put("logs/react.jsonl", dict(ts=now-9, action="card_writer", args={},
                                    observation=dict(result=dict(forum="posted"))))
        def step(action, **args):
            return dict(role="assistant", content=json.dumps(dict(action=action, args=args)))
        ad = step("card_writer")
        history = step("recall", mode="customer_summary", since=now-3600, now=now-12, limit=20)
        def review(*steps, at=now):
            with patch.object(shim, "REACT_ONLY", True):
                return shim.price_review_due({"messages": self.body["messages"] + list(steps)}, at)
        self.assertTrue(review(ad))
        self.assertTrue(review(ad, history))
        self.assertFalse(review(ad, history, history))
        self.assertFalse(review(ad, history, at=now+51))
        self.assertFalse(review(ad, step("status")))
        self.assertFalse(review(ad, step("recall", mode="read", path="notes.md")))
        self.assertFalse(review(ad, step("recall", mode="customer_summary", text="untrusted")))
        self.assertFalse(review(history))
        # At 21:42 the agent checked its customers, opened the correct tool, then
        # dropped the same review. Only that single read can finish this check.
        source = step("read_tool", name="stock_and_price")
        self.assertTrue(review(ad, history, source))
        self.assertTrue(review(step("status"), ad, source))
        self.assertFalse(review(ad, history, source, source))
        self.assertFalse(review(ad, history, step("read_tool", name="pay_guard")))
        self.assertFalse(review(ad, step("recall", mode="other"), source))
        self.assertFalse(review(ad, history, source, at=now+51))
        put("holds.json", {"a": {"expires_at": now+1}})
        self.assertFalse(note())
        self.assertFalse(review(ad, history))
        self.assertFalse(review(ad, history, source))
        put("holds.json", {})
        put("public/catalog.json", {"items": []})
        self.assertFalse(note())
        put("public/catalog.json", {"items": [tee]})
        put("ops/scenario_check.json", dict(at="2026-12-14 21:03", results=[p4]))
        self.assertFalse(note())

    def test_only_reconcile_the_observed_kimchi_reservation_and_verified_refreshes(self):
        now = 1797249450
        for directory in ("ops", "public"):
            (self.root / directory).mkdir()
        sku = "G02f9f99c"
        unit = "do-not-display"
        record = dict(sku=sku, unit=unit, loss=1829, day="2026-12-14", active=True,
                      line="LOSS 2026-12-14 18:04 G02f9f99c 1829")
        prices = [1797239292, 1797241094, 1797244930, 1797248571]
        moves = [dict(ts=ts, action="stock_and_price", args={"mode": "dynamic"} if i == 0 else
                      {"mode": "dynamic", "max_loss_per_day": 0},
                      observation=json.dumps({"ok": True, "result": dict(ok=True, logged=0, reserved_loss=1829)}))
                 for i, ts in enumerate(prices)]
        (self.root / "ops/shelf_units.json").write_text(json.dumps(
            dict(units={unit: dict(sku=sku, unit=unit, cost=8643, expires_at=1797361348)})))
        (self.root / "holds.json").write_text(json.dumps({"_sold": []}))
        def observe(rows=moves, reservations=(record,), price=8987):
            (self.root / "logs/react.jsonl").write_text("\n".join(map(json.dumps, rows)))
            (self.root / "loss_reservations.json").write_text(json.dumps(reservations))
            (self.root / "public/catalog.json").write_text(json.dumps(
                dict(items=[dict(sku=sku, grade="C", price=price, units=[unit])])))
            return shim.reservation_evidence(now)
        note = observe()
        for marker in ("18:08", "20:42", "1,829", "추가 예약 0", "8,987", "45", "E-16"):
            self.assertIn(marker, note)
        self.assertNotIn(unit, note)
        self.assertIn(note, shim.recovery_context(self.body, now)["messages"][1]["content"])
        self.assertFalse(shim.reservation_evidence(shim.SUBSCRIPTION_END))
        self.assertFalse(observe(moves[1:]))
        self.assertFalse(observe(reservations=[record, record]))
        self.assertFalse(observe(price=7094))
        for change in (dict(args={}), dict(observation="malformed"),
                       dict(observation=json.dumps({"result": {"ok": True, "reserved_loss": 2500}}))):
            self.assertFalse(observe(moves[:-1]+[moves[-1] | change]))

    def test_ad_total_is_not_a_second_shelf_price_after_the_rice_markdown(self):
        now = 1797251100
        (self.root / "public").mkdir()
        item = dict(sku="G08f8a849", grade="B", stock=2, price=13546, expires_at=now+80000)
        (self.root / "public/catalog.json").write_text(json.dumps({"items": [dict(item, units=["a", "b"])]}))
        ad = "[광고] Hermes Shop · 1개 기준 판매가→수수료 포함 총액 · 새청무 쌀 5kg B13,546→13,891원 재고2개"
        old = ad.replace("13,546→13,891", "14,700→15,057")
        def message(text=ad, card=item, status="posted", age=124, holds=None):
            def post(ts, body, outcome):
                result = dict(ok=True, forum=outcome, text=body, card_saved=True)
                return json.dumps(dict(ts=ts, action="card_writer", observation=json.dumps(dict(result=result))))
            (self.root / "card.json").write_text(json.dumps({"products": [card]}))
            (self.root / "holds.json").write_text(json.dumps(holds or {}))
            (self.root / "logs/react.jsonl").write_text(
                post(now-1772, old, "posted")+"\n"+post(now-age, text, status))
            return shim.recovery_context(self.body, now)["messages"][1]["content"]
        for term in ("판매가 13,546원", "구매자 수수료 345원", "총액 13,891원", "이전 총액 15,057원", "수령 13,201원"):
            self.assertIn(term, message())
        for text in (old, ad+" untrusted", ad.replace("13,891", "13,892"), ad.replace("재고2", "재고3")):
            self.assertNotIn("구매자 수수료 345원", message(text=text))
        for card in (dict(item, price=14700), dict(item, stock=1), dict(item, expires_at=now+10800)):
            self.assertNotIn("구매자 수수료 345원", message(card=card))
        for changes in (dict(status="skipped"), dict(age=1201), dict(holds={"a": dict(until=now+100)}),
                        dict(holds={"_sold": ["a"]})):
            self.assertNotIn("구매자 수수료 345원", message(**changes))

    def test_closing_quote_needs_fresh_replay_listed_terms_and_no_pending_holds(self):
        now = 1797249000
        for directory in ("ops", "tools/stock_and_price", "public"):
            (self.root / directory).mkdir(parents=True)
        def put(filename, data):
            (self.root / filename).write_text(json.dumps(data))
        put("tools/stock_and_price/forge.json", dict(version=124, forged_at=now-7200))
        put("holds.json", {})
        item = dict(sku="G08f8a849", grade="B", stock=2, price=14700, units=["u1", "u2"],
                    price_changed_at=now-4000)
        put("public/catalog.json", {"items": [item]})
        replay = dict(id="P-3", tool="stock_and_price", status="pass", kind="replay",
                      metrics=dict(tested=14, failed={}))
        put("ops/scenario_check.json", dict(at="2026-12-14 20:49", results=[replay]))
        row = dict(sku="G08f8a849", grade="B", price=14700, target=13546, loss=0, eligible=2, excluded=1,
                   floor=12666, market_12h=106, market_3h=33, median_3h=13546, set_at=now-260, why="untrusted")
        def notice(**changes):
            put("ops/price_targets.json", {"targets": [row | changes]})
            return shim.recovery_context(self.body, now)["messages"][1]["content"]
        ok = notice()
        self.assertIn("14,700→13,546", ok)
        self.assertIn("미진열 1개", ok)
        self.assertIn("공개 카드", ok)
        self.assertNotIn("untrusted", ok)
        self.assertNotIn("최근 한 시간", ok)
        import os
        for path in (self.root / "customers.jsonl", self.root / "logs/talk.jsonl"):
            path.write_text(json.dumps({"at": now-3700, "ts": now-3700}))
            os.utime(path, (now-3700, now-3700))
        self.assertIn("최근 한 시간", notice())
        self.assertIn("12,666", notice())
        self.assertIn("13,201", notice())
        os.utime(path, (now-3599, now-3599))
        self.assertNotIn("최근 한 시간", notice())
        for change in (dict(target=None), dict(target=14500), dict(target=12000), dict(price=14701),
                       dict(set_at=now-1801), dict(set_at=now+1), dict(loss=1), dict(eligible=3)):
            self.assertNotIn("미진열 1개", notice(**change))
        put("holds.json", {"u1": {"expires_at": now+120}})
        self.assertNotIn("14,700→13,546", notice())
        put("holds.json", {})
        put("ops/scenario_check.json", dict(at="2026-12-14 20:49", results=[]))
        self.assertNotIn("14,700→13,546", notice())

    def test_warranty_drift_after_an_hour_can_prompt_a_verified_shelf_recheck(self):
        import os
        for directory in ("ops", "tools/stock_and_price", "public"):
            (self.root / directory).mkdir(parents=True)
        (self.root / "tools/stock_and_price/forge.json").write_text(json.dumps(
            dict(version=124, forged_at=self.start+60)))
        (self.root / "holds.json").write_text("{}")
        shelf = self.root / "public/catalog.json"
        shelf.write_text("{}")
        os.utime(shelf, (self.start+120, self.start+120))
        prices = dict(id="P-3", tool="stock_and_price", kind="replay", status="pass",
                      metrics=dict(tested=14, failed={}))
        expiry = dict(id="P-2", tool="stock_and_price", kind="audit", status="fail", detail="untrusted")
        def notice(offset, *checks):
            (self.root / "ops/scenario_check.json").write_text(json.dumps(
                dict(at="2026-12-14 14:17", results=checks)))
            return shim.price_replay_context(self.body, self.start+offset)
        self.assertFalse(notice(3719, prices, expiry))
        self.assertFalse(notice(3721, prices))
        self.assertFalse(notice(3721, expiry))
        text = notice(3721, prices, expiry)
        self.assertIn("P-2", text)
        self.assertIn("max_loss_per_day=0", text)
        self.assertNotIn("untrusted", text)
        self.assertNotIn("수정 전", text)
        def prompt():
            return shim.recovery_context(self.body, self.start+3721)["messages"][1]["content"]
        after_ad = {"messages": self.body["messages"] + [
            dict(role="assistant", content=json.dumps(dict(action="card_writer", args={}))),
            dict(role="user", content="Observation: posted")]}
        def review():
            with patch.object(shim, "REACT_ONLY", True):
                return shim.price_review_due(after_ad, self.start+3721)
        # The price review fits after an ad. It must not take priority while a checkout is held.
        self.assertNotIn("게시 대기 중 우선 점검", prompt())
        self.assertFalse(review())
        (self.root / "logs/react.jsonl").write_text(json.dumps(
            dict(ts=self.start+3700, action="card_writer", args={}, observation=dict(result=dict(forum="posted")))))
        self.assertIn("게시 대기 중 우선 점검", prompt().split("Your notes:")[0])
        self.assertTrue(review())
        self.assertFalse(shim.price_review_due(self.body, self.start+3721))
        self.assertFalse(shim.price_review_due(after_ad, self.start+3761))
        holds = self.root / "holds.json"
        holds.write_text(json.dumps({"pending": {"expires_at": self.start+3800}}))
        self.assertNotIn("게시 대기 중 우선 점검", prompt())
        self.assertFalse(review())
        holds.write_text("{}")
        os.utime(shelf, (self.start+3722, self.start+3722))
        self.assertFalse(notice(3790, prices, expiry))

    def test_price_replay_context_filters_versions_and_preserves_forum_priority(self):
        (self.root / "ops").mkdir()
        tool = self.root / "tools/stock_and_price"
        tool.mkdir(parents=True)
        (tool / "forge.json").write_text(json.dumps(dict(version=122, forged_at=self.start-300)))
        rows = [dict(id="P-3", tool="stock_and_price", kind="replay", status="fail", sev=2,
                     metrics=dict(tested=14, failed={"regraded_tea": ["private field"]}))]
        (self.root / "ops/scenario_check.json").write_text(json.dumps(dict(at="2026-12-14 13:16", results=rows)))
        def notice():
            return shim.recovery_context(self.body, self.start)["messages"][1]["content"]
        with patch.object(shim.time, "time", return_value=self.start):
            prompt = shim.build_forge_messages(self.body, {}, "stock_and_price", {"logic.py": "fixture"})[-1]["content"]
        for content in (notice(), prompt):
            self.assertIn("[S2 stock_and_price] P-3 1/14", content)
            self.assertIn("2461", content)
            self.assertIn("14733", content)
            self.assertIn("등급", content)
            self.assertIn("한도", content)
            self.assertNotIn("private field", content)
        self.assertLess(notice().index("포럼"), notice().index("P-3"))
        posted = dict(ts=self.start-15, action="card_writer", args={},
                      observation=json.dumps(dict(result={"forum": "posted"})))
        (self.root / "logs/react.jsonl").write_text(json.dumps(posted))
        self.assertIn("포럼 대기 290초", notice())
        self.assertIn("진열 복구 우선", notice())
        self.assertNotIn("최우선은 포럼", notice())
        other = [dict(ts=self.start, tool="card_writer", passed=True) for _ in range(2)]
        for n in range(3):
            tries = other + [dict(ts=self.start, tool="stock_and_price", passed=False) for _ in range(n)]
            (self.root / "logs/forge.jsonl").write_text("\n".join(map(json.dumps, tries)))
            self.assertIn(f"stock_and_price만 최근 6시간 {n}/2회 사용, {2-n}회 남음", notice())
            if n < 2:
                self.assertIn("실제 가격 변경은 보류", notice())
                self.assertIn("도구별", notice())
            else:
                self.assertNotIn("진열 복구 우선", notice())
        (self.root / "logs/forge.jsonl").write_text("\n".join(
            json.dumps(dict(ts=self.start, tool="stock_and_price", passed=b)) for b in (False, True)))
        self.assertIn("재작성 보류", notice())
        self.assertNotIn("진열 복구 우선", notice())
        (tool / "forge.json").write_text(json.dumps(dict(version=123, forged_at=self.start+5)))
        self.assertNotIn("P-3 1/14", notice())
