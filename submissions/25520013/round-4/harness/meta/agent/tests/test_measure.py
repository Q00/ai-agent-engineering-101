"""measure.py's efficiency metrics, on a small fake shop: the real script is run with HOME pointing at a temp
folder, so the shop is never read. No network, no model.

  /usr/bin/python3 -m unittest -v tests.test_measure        (from the agent folder)
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEASURE = os.path.join(os.path.dirname(A), "measure.py")  # ~/r4-v1/meta/measure.py

GOAL = """가게 목표.

[tool_a logic.py, 그대로 쓴다]
def run(a, kit):
    return {}
[tool_a test.py, 그대로 쓴다]
def test(run, kit):
    assert run({}, kit) == {}

[매 실행] 먼저 Your tools 목록을 보고 score, buy, sync, memo 중 빠진 것이 있으면 다른 일보다 먼저 그것을 만든다. 그다음 score → sync → buy(샀으면 sync 다시) → memo → sleep한다.
"""


def step(ts, action, obs='{"ok": true, "result": 1}', thought="생각 열 글자이다.", args=None):
    return {"ts": ts, "thought": thought, "action": action, "args": args or {}, "observation": obs}


class Efficiency(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="r4meta-measure-")
        r = self.home + "/r4-v1"
        for d in ("agent/logs", "agent/data", "agent/tools/score", "meta/agent"):
            os.makedirs(f"{r}/{d}")
        self.now = now = time.time()
        dump = lambda p, x: open(p, "w").write(json.dumps(x, ensure_ascii=False))
        dump(r + "/agent/agent.json", {"goal": GOAL})
        t = now - 3000
        rows = [step(now - 4 * 3600, "memo"), step(now - 4 * 3600 + 5, "sleep", "")]  # a run before the window
        # run 1: the fixed order, with the follow-up the goal allows and one off-list tool
        rows += [step(t + i, a) for i, a in enumerate(["score", "sync", "buy", "sync", "peek", "memo"])] + [step(t + 9, "sleep", "")]
        # run 2: buy called twice with the same args (a repeat), one failed call that names a timeout
        t += 600
        rows += [step(t, "score"), step(t + 1, "sync"), step(t + 2, "buy", '{"ok": false, "error": "timed out after 180 s"}'), step(t + 3, "buy"),
                 step(t + 4, "memo", thought="x" * 30), step(t + 5, "sleep", "")]
        # run 3: memo before buy (reordered), score skipped
        t += 600
        rows += [step(t, "sync"), step(t + 1, "memo"), step(t + 2, "buy"), step(t + 3, "sleep", "")]
        rows += [step(t + 600, "score")]  # a run still going on: not a finished run
        with open(r + "/agent/logs/react.jsonl", "w") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
        with open(r + "/agent/logs/forge.jsonl", "w") as f:
            for ts, ok in ((now - 100000, False), (now - 5000, True), (now - 4000, True), (now - 3000, False)):
                f.write(json.dumps({"ts": ts, "tool": "buy", "version": 1, "passed": ok, "error": None if ok else "x"}) + "\n")
        hms = lambda ts: time.strftime("%H:%M:%S", time.localtime(ts))
        with open(r + "/agent/logs/agent-kit.log", "w") as f:
            f.write(f"{hms(now - 30 * 3600)} [mind] model call failed: TimeoutError: The read operation timed out\n")
            f.write(f"{hms(now - 20 * 3600)} [mind] model call failed: TimeoutError: The read operation timed out\n")
            f.write(f"{hms(now - 7200)} [mind] model call failed: ValueError: bad answer\n")
            f.write(f"{hms(now - 7000)} [mind] model call failed: TimeoutError: The read operation timed out\n")
            f.write(f"{hms(now - 60)} [mind] score | 생각\n")
        dump(r + "/meta/deploys.json", [{"version": "v1", "ts": now - 200000, "status": "kept"}, {"version": "v2", "ts": now - 50000, "status": "rolled_back"},
                                        {"version": "v3", "ts": now - 40000, "status": "kept"}, {"version": "v4", "ts": now - 600, "status": "watch"}])
        open(r + "/agent/notes.md", "w").write("가나다라마")
        open(r + "/run.log", "w").close()
        dump(r + "/agent/data/lessons.json", ["a", "b", "c"])

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def measure(self):
        p = subprocess.run([sys.executable, MEASURE, "3"], capture_output=True, text=True, env=dict(os.environ, HOME=self.home))
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        m = json.loads(p.stdout.strip().splitlines()[-1])
        return m, {e["id"]: e for e in m["efficiency"]}

    def test_every_metric_has_n_and_period(self):
        m, e = self.measure()
        for x in m["efficiency"]:
            self.assertTrue({"group", "id", "ko", "en", "value", "n", "period", "detail"} <= set(x), x)
            self.assertIsInstance(x["n"], int)
            self.assertTrue(x["period"])
        self.assertEqual(m["context"]["notes_chars"], 5)  # chars, not bytes

    def test_context_wasted_calls_and_judgment(self):
        _, e = self.measure()
        self.assertEqual(e["goal_chars"]["value"], len(GOAL))
        code = len("def run(a, kit):\n    return {}\n") + len("def test(run, kit):\n    assert run({}, kit) == {}")
        self.assertEqual((e["goal_code_pct"]["value"], e["goal_code_pct"]["n"]), (round(100 * code / len(GOAL), 1), 1))
        ok = len('{"ok": true, "result": 1}')
        bad = len('{"ok": false, "error": "timed out after 180 s"}')
        self.assertEqual((e["obs_chars_per_run"]["value"], e["obs_chars_per_run"]["n"]), (round((6 * ok + 4 * ok + bad + 3 * ok) / 3), 3))
        # 18 steps in the window (17 in finished runs + the open one); only `peek` is off the per-run list
        self.assertEqual((e["off_list_call_pct"]["value"], e["off_list_call_pct"]["n"]), (round(100 / 18, 1), 18))
        self.assertIn("peek 1", e["off_list_call_pct"]["detail"])
        # same tool and args again in one run: sync in run 1 (the allowed follow-up), buy in run 2 (its args are the same)
        self.assertEqual((e["dup_call_pct"]["value"], e["dup_call_pct"]["n"]), (round(100 * 2 / 17, 1), 17))
        self.assertIn("1 calls are the follow-up the goal itself allows (sync after buy)", e["dup_call_pct"]["detail"])
        self.assertEqual(e["thought_chars_mean"]["n"], 18)
        self.assertEqual(e["thought_chars_mean"]["value"], round((17 * len("생각 열 글자이다.") + 30) / 18, 1))
        # run 1 keeps the order (the follow-up and the off-list call do not count), run 2 repeats, run 3 skips and reorders
        self.assertEqual((e["order_differs_pct"]["value"], e["order_differs_pct"]["n"]), (66.7, 3))
        self.assertIn("repeated 1, skipped 1, reordered 1", e["order_differs_pct"]["detail"])
        self.assertIn("fixed order score > ... > sleep (5 steps)", e["order_differs_pct"]["detail"])

    def test_failures_timeouts_and_forge(self):
        _, e = self.measure()
        self.assertEqual((e["tool_fail_pct"]["value"], e["tool_fail_pct"]["n"]), (round(100 / 18, 1), 18))
        self.assertEqual(e["tool_timeouts"]["value"], 1)
        self.assertEqual((e["forge_fail_pct_24h"]["value"], e["forge_fail_pct_24h"]["n"]), (33.3, 3))
        self.assertEqual((e["forge_fail_pct_all"]["value"], e["forge_fail_pct_all"]["n"]), (50.0, 4))
        self.assertEqual((e["forge_seconds_mean"]["value"], e["forge_seconds_mean"]["n"]), (None, 0))
        self.assertIn("no duration field", e["forge_seconds_mean"]["detail"])
        # the kit log has no dates: 2 h ago is in the window, 20 h ago in the day, 30 h ago only in the whole log
        self.assertEqual([e[k]["value"] for k in ("model_timeouts_window", "model_timeouts_24h", "model_timeouts_all")], [1, 2, 3])
        self.assertIn("2 failed model calls of any kind", e["model_timeouts_window"]["detail"])

    def test_meta_and_memory(self):
        _, e = self.measure()
        self.assertEqual((e["deploy_keep_pct_24h"]["value"], e["deploy_keep_pct_24h"]["n"]), (50.0, 2))  # v2, v3; v4 is on watch
        self.assertEqual((e["deploy_keep_pct_all"]["value"], e["deploy_keep_pct_all"]["n"]), (66.7, 3))
        self.assertIn("still on watch 1", e["deploy_keep_pct_all"]["detail"])
        self.assertEqual((e["decision_hit_pct_all"]["value"], e["decision_hit_pct_all"]["n"]), (None, 0))  # no scored file: n = 0
        self.assertEqual((e["notes_chars"]["value"], e["lessons_items"]["value"]), (5, 3))
        self.assertEqual((e["playbook_items"]["value"], e["playbook_items"]["n"]), (0, 0))
        self.assertEqual((e["playbook_helpful_pct"]["value"], e["playbook_helpful_pct"]["n"]), (None, 0))

    def test_scored_decisions_and_a_playbook(self):
        r = self.home + "/r4-v1"
        with open(r + "/meta/agent/decisions_scored.jsonl", "w") as f:
            for src, v in (("labpc", "맞음"), ("labpc", "틀림"), ("labpc", "맞음"), ("labpc", "판단 불가"), ("orca", "틀림")):
                f.write(json.dumps({"source": src, "verdict": v, "decision_ts": self.now - 7 * 3600, "scored_at": self.now - 100}, ensure_ascii=False) + "\n")
        with open(r + "/agent/data/playbook.json", "w") as f:
            json.dump({"items": [{"text": "a", "helpful": 2, "harmful": 0}, {"text": "b", "helpful": 0, "harmful": 1}, {"text": "c", "helpful": 1}, {"text": "d", "helpful": 0}]}, f)
        _, e = self.measure()
        self.assertEqual((e["decision_hit_pct_labpc"]["value"], e["decision_hit_pct_labpc"]["n"]), (66.7, 3))
        self.assertIn("not judgeable 1", e["decision_hit_pct_labpc"]["detail"])
        self.assertIn(time.strftime("%m-%d %H:%M", time.localtime(self.now - 7 * 3600)), e["decision_hit_pct_labpc"]["period"])  # when decided
        self.assertEqual((e["decision_hit_pct_orca"]["value"], e["decision_hit_pct_orca"]["n"]), (0.0, 1))
        self.assertEqual((e["playbook_items"]["value"], e["playbook_helpful_pct"]["value"], e["playbook_helpful_pct"]["n"]), (4, 50.0, 4))


if __name__ == "__main__":
    unittest.main()
