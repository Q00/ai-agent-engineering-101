from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from harness import health


class HarnessDetectionTests(unittest.TestCase):
    def test_replays_rice_observed_before_two_repeat_buy_decisions(self):
        rice = "G08f8a849"
        observations = [
            ("look", f"쌀 5kg({rice}) B 31개 · 최근 24h 판매 13개 · 약 57시간분"),
            ("buy", f"확정 등급 {rice} A 1개 B 1개 / 쌀 5kg({rice}) B 32개 · 최근 24h 판매 13개 · 약 59시간분"),
            ("look", f"쌀 5kg({rice}) B 32개 · 최근 24h 판매 13개 · 약 59시간분"),
            ("buy", f"확정 등급 {rice} A 1개 B 1개 / 쌀 5kg({rice}) B 33개 · 최근 24h 판매 13개 · 약 61시간분"),
        ]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "agent/logs/react.jsonl"
            path.parent.mkdir(parents=True)
            rows = [{"ts": 100 + i, "action": name, "observation": json.dumps({"ok": True, "result": obs})}
                    for i, (name, obs) in enumerate(observations)]
            path.write_text("\n".join(map(json.dumps, rows)) + "\n")
            report = health.replay(root, 100, 104)
            self.assertFalse(health.replay(root, 102, 104)["decision_repeated_with_observation"]["flag"])
        signal = report["decision_repeated_with_observation"]
        self.assertTrue(signal["flag"])
        self.assertEqual([(case["sku"], case["grade"], case["n"]) for case in signal["cases"]], [(rice, "B", 2)])
        self.assertEqual(signal["cases"][0]["intervals"][-1]["after"], (33, 13, 61))

    def test_replays_repeated_partial_rice_buy_and_repeated_forum_reply_failures(self):
        def event(ts, action, args, output):
            return dict(ts=ts, action=action, args=args, observation=json.dumps({"ok": True, "result": output}))

        sku, post = "G08f8a849", 151990
        request = {"items": [{"sku": sku, "grade": "B", "qty": 4}]}
        events = [
            event(18, "buy", request, f"매입 확정 1개 / 확정 등급 {sku} B 1개 / 쌀 5kg({sku}) B 30개 · 최근 24h 판매 9개 · 약 80시간분"),
            event(19, "look", {}, f"포럼 {post}번 · issue · 미답"),
            event(21, "forum", {"mode": "reply", "id": str(post)}, "FAIL: 확인한 글 id가 필요합니다."),
            event(25, "forum", {"mode": "read", "id": str(post)}, f"{post}번 issue new"),
            event(33, "forum", {"mode": "reply", "id": f"{post}번"}, "FAIL: 포럼 이력 확인 실패"),
            event(60, "buy", request, f"매입 확정 0개 / 쌀 5kg({sku}) B 30개 · 최근 24h 판매 12개 · 약 60시간분"),
        ]
        found = health.evaluate_evidence(events)["decision_repeated_with_observation"]
        self.assertTrue(found["flag"])
        cases = {case["action"]: case for case in found["cases"]}
        self.assertEqual((cases["buy"]["sku"], cases["buy"]["grade"], cases["buy"]["requested"]), (sku, "B", 4))
        self.assertEqual([part["confirmed"] for part in cases["buy"]["intervals"]], [1, 0])
        self.assertEqual(cases["forum"]["post_id"], post)
        self.assertEqual(cases["forum"]["n"], 2)

    def test_health_tick_records_each_case_and_does_not_count_prior_review_as_a_fix(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "agent/data"
            data.mkdir(parents=True)
            (data / "stock.json").write_text(json.dumps({"units": [{"unit": "a", "sku": "rice"}]}))
            (data / "prices.json").write_text("{}")
            first = health.tick(root, 100_000)
            self.assertEqual(first["active_cases"], ["observation_wrong_or_missing"])
            self.assertEqual(first["review_pending"], ["observation_wrong_or_missing"])

            # Only a checked action for the corresponding case counts as a fix.
            health.review(root, first, {"run": "test", "incident_actions": {"observation_wrong_or_missing": "v1.99"},
                                       "queue_ops": [{"op": "draft", "ok": False, "version": "v1.99"}]}, 100_001)
            second = health.tick(root, 100_002)
            self.assertEqual(second["review_pending"], [])
            self.assertFalse(second["reviews"]["observation_wrong_or_missing"]["resolved"])
            self.assertEqual(health.tick(root, 103_601)["review_pending"], ["observation_wrong_or_missing"])
            (data / "prices.json").write_text(json.dumps({"a": {"price": 5000}}))
            self.assertEqual(health.tick(root, 103_610)["active_cases"], [])
            log = list(health.rows(root / "meta/agent/decisions.jsonl"))
            self.assertEqual(len(log), 2)

    def test_detected_repetition_is_published_to_look_and_journaled_once(self):
        from unittest.mock import patch
        case = dict(action="buy", sku="G08f8a849", grade="B", requested=5, n=2,
                    intervals=[dict(ts=60, observed={"stock": (30, 11, 65)}, confirmed=0)])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "agent/toolsrc/look/logic.py"
            source.parent.mkdir(parents=True)
            source.write_text("EVIDENCE_FEEDBACK = True")
            def snapshot(_root, now):
                return dict(ts=now, active_cases=["decision_repeated_with_observation"],
                            signals={"decision_repeated_with_observation": {"flag": True, "cases": [case]}})
            with patch.object(health, "evaluate", side_effect=snapshot):
                first = health.tick(root, 100)
                health.tick(root, 110)
            actions = list(health.rows(root / "meta/agent/decisions.jsonl"))
            self.assertEqual([r["action"] for r in actions], ["health_detection", "health_environment_followup"])
            action = first["environment_followups"][0]
            self.assertEqual(action["status"], "published")
            self.assertIn("보유 30개 약 65시간분", action["line"])

    def test_meta_cycle_rejects_shop_strategy_policy_proposal(self):
        import cycle

        with TemporaryDirectory() as directory:
            path = Path(directory) / "out"
            path.mkdir()
            self.assertIsNone(cycle.apply_policy_edit(directory, "fixture"))
            (path / "policy_values.json").write_text(json.dumps({"set": {"food_c_cap": {"G08f8a849": 0}}}))
            with self.assertRaisesRegex(ValueError, "정책값"):
                cycle.apply_policy_edit(directory, "fixture")

    def test_incident_draft_enters_review_with_its_source_identity(self):
        from unittest.mock import patch
        import cycle
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            state = repo / "meta"
            (state / "own_drafts").mkdir(parents=True)
            run = state / "run"
            (run / "out").mkdir(parents=True)
            goal = "fixture goal"
            (run / "out/draft.v1.999.goal.txt").write_text(goal)
            (state / "own_drafts/index.json").write_text(json.dumps({
                "v1.999": {"run": run.name, "sha": cycle.sha(goal),
                            "checked": {"tests_ran": True, "tests": {"look": True}}},
            }))
            live = {"goal": goal}
            queue = {"entries": []}
            sources = {"look": {"logic": "old"}}
            with (patch.object(cycle, "STATE", str(state)), patch.object(cycle, "AG", str(repo / "agent")),
                  patch.object(cycle.toolsource, "read", return_value=sources),
                  patch.object(cycle.limits, "check_content", return_value=[]),
                  patch.object(cycle, "draft_changes", return_value=["look"]),
                  patch.object(cycle, "git_commit", return_value=True)):
                result = cycle.apply_queue_ops(str(run), queue, live, [], 100000,
                                               [{"op": "draft", "version": "v1.999", "new": True}],
                                               incident_review=True)
            self.assertTrue(result[0]["ok"], result)
            entry = queue["entries"][0]
            self.assertEqual(entry["status"], "review")
            self.assertEqual(entry["incident_base_sources_sha256"], cycle.limits.sealed_digest(sources))
            self.assertIn("awaiting incident draft review", str(cycle.limits.check_queue(entry, "v1.999", [], 100000)))
