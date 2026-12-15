#!/usr/bin/env python3
"""Whole cycles against a fake shop tree, with a canned model answer. No model call, no network, and the real
shop is never touched: R4META_ROOT and R4META_STATE point into a temp folder, and deploy.py, measure.py and
watchdog.py there are stubs that only record how they were called.

  /usr/bin/python3 -m unittest -v tests.test_cycle        (on labpc, from the agent folder; needs bin/bwrap)

The tool-block tests inside these cycles are real: the kit's forge_runner.py runs the blocks in the jail.
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, A)
import limits as L  # noqa: E402

REAL = os.path.expanduser("~/r4-v1")
FIX = A + "/tests/fixtures"
LIVE = json.load(open(A + "/tests/fixtures/agent.v1.42.json"))
G = LIVE["goal"]
TOOLS = L.expected_tools(G) + ["restock_status"]

DEPLOY_STUB = r"""
import json, os, shutil, sys, time
MD = os.path.dirname(os.path.abspath(__file__)); AG = os.path.dirname(MD) + '/agent'
a = sys.argv[1:]
open(MD + '/deploy_calls.jsonl', 'a').write(json.dumps(a) + '\n')
check = '--check' in a
errs = []
if check and os.path.isfile(MD + '/deploy_check_errors.json'):
    remaining = json.load(open(MD + '/deploy_check_errors.json'))
    if remaining:
        errs = remaining.pop(0)
        json.dump(remaining, open(MD + '/deploy_check_errors.json', 'w'))
print(json.dumps({'version': a[0], 'prev': 'v1.42', 'rebuild': [], 'errors': errs}))
if errs:
    sys.exit(1)
if not check:
    shutil.copy(a[1], AG + '/agent.json')
    deps = json.load(open(MD + '/deploys.json'))
    deps.append({'version': a[0], 'ts': int(time.time()), 'prev': 'v1.42', 'status': 'watch'})
    json.dump(deps, open(MD + '/deploys.json', 'w'))
    print('deployed', a[0])
"""
MEASURE_STUB = "import os\nprint(open(os.path.dirname(os.path.abspath(__file__)) + '/measure_canned.json').read())\n"
WATCHDOG_STUB = r"""
import json, os
MD = os.path.dirname(os.path.abspath(__file__))
def restart_with(snap):
    open(MD + '/restart_calls.jsonl', 'a').write(json.dumps(snap) + '\n')
    return MD + '/snap/failed-test'
def wr(p, obj):
    json.dump(obj, open(p, 'w'))
"""

SCHEDULED_CYCLE_STUB = r"""
import sys
from unittest.mock import patch

sys.path.insert(0, sys.argv.pop(1))
import cycle

fake = sys.argv.pop(1)
with patch.object(cycle, "automatic_queue_ready", return_value=True), \
     patch.object(cycle.judge, "run_codex", side_effect=lambda run, prompt: cycle.judge.run_fake(run, fake)):
    sys.exit(cycle.main())
"""


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@unittest.skipUnless(
    os.path.exists(A + "/bin/bwrap") and os.path.isdir(REAL + "/.venv"),
    "needs labpc (bwrap and the kit)",
)
class Cycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r4meta-test-")
        self.root, self.state = self.tmp + "/shop", self.tmp + "/state"
        ag, md = self.root + "/agent", self.root + "/meta"
        for d in (
            ag + "/data",
            ag + "/logs",
            md + "/snap/v1.42",
            md + "/snap/v1.41r",
            self.state + "/drafts",
        ):
            os.makedirs(d)
        json.dump(LIVE, open(ag + "/agent.json", "w"), ensure_ascii=False)
        for t in TOOLS:
            os.makedirs(f"{ag}/tools/{t}")
            open(f"{ag}/tools/{t}/logic.py", "w").write(
                "def run(a, kit):\n    return {}\n"
            )
        json.dump({}, open(ag + "/tools/index.json", "w"))
        now = int(time.time())
        self.deploys = [
            {
                "version": "v1.41r",
                "ts": now - 200000,
                "status": "kept",
                "prev": "v1.41",
            },
            {
                "version": "v1.42",
                "ts": now - 150000,
                "status": "kept",
                "prev": "v1.41r",
            },
        ]
        json.dump(self.deploys, open(md + "/deploys.json", "w"))
        last = {
            "ts": now - 60,
            "rank": 7,
            "n": 51,
            "cash": 123456,
            "sales_2h": 30,
            "buys_2h": 20,
            "revenue_2h": 400000,
            "alive": True,
            "verdict": "ok",
        }
        open(md + "/state.jsonl", "w").write(json.dumps(last) + "\n")
        audit = {
            t: {
                "in_goal": t != "restock_status",
                "loaded": True,
                "calls": 4,
                "fails": 0,
                "life_fail_rate": 0.0,
                "last_use_min": 5,
                "forges": [],
            }
            for t in TOOLS
        }
        measure = {
            "ts": now,
            "hours": 3.0,
            "watchdog": {
                "ticks": 18,
                "first": {
                    "ts": now - 10800,
                    "rank": 8,
                    "cash": 100000,
                    "sales_2h": 25,
                    "stock_cost": 50000,
                },
                "last": last,
                "alerts": [],
            },
            "deploys": self.deploys,
            "deploys_24h": 0,
            "tools": audit,
            "extra_tools": ["restock_status"],
            "context": {
                "goal_chars": len(G),
                "notes_chars": 0,
                "notes_head": "",
                "demand_lines": 0,
                "steps": 0,
                "write_note_calls": 0,
                "model_timeouts": 0,
            },
            "refunds": {
                "approved": 0,
                "paid": 0,
                "pending": 0,
                "errors": [],
                "review": 0,
                "claims_window": 0,
            },
            "customers": {
                "asks_window": 0,
                "signed_window": 0,
                "regulars": 0,
                "summary": {},
            },
            "restock_last": [],
            "score": {},
            "regulars_model": {},
        }
        json.dump(measure, open(md + "/measure_canned.json", "w"))
        open(md + "/measure.py", "w").write(MEASURE_STUB)
        open(md + "/deploy.py", "w").write(DEPLOY_STUB)
        open(md + "/watchdog.py", "w").write(WATCHDOG_STUB)
        # fixed copies of the queue and its drafts, not the live ones (they change with every deploy and rollback)
        q = json.load(open(FIX + "/queue.json"))
        q["entries"][0]["requires"] = {}
        json.dump(q, open(self.state + "/queue.json", "w"), ensure_ascii=False)
        for f in os.listdir(FIX + "/drafts"):
            shutil.copy(f"{FIX}/drafts/{f}", f"{self.state}/drafts/{f}")
        self.env = dict(
            os.environ,
            R4META_ROOT=self.root,
            R4META_STATE=self.state,
            R4META_NO_SCORECARD="1",
            R4META_VERIFY_WAIT="0",
            R4META_STATE_WAIT="0",
            R4META_VENV=REAL + "/.venv",
            R4META_RUNNER=REAL + "/market-kit/forge_runner.py",
            R4META_RESTOCK=json.dumps({"open": False, "opens_at": time.time() + 3000}),
            PYTHONDONTWRITEBYTECODE="1",
        )

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cycle(self, proposal, goal_new=None, env=None, diagnosis="## 성적\n(시험)\n" + "시험용 진단 문장입니다. " * 20,
              drafts=None, queue_only=False, scheduled=False, automatic_queue=False):
        fake = self.tmp + "/answer.json"
        base = {
            "version": None,
            "tools": [],
            "hold_hours": 0,
            "reason": "시험",
            "summary": ["1", "2", "3"],
            "alternatives": [{"option": "대안 하나", "why_not": "이유 하나"}, {"option": "대안 둘", "why_not": "이유 둘"}],
            "expected": {"metric": "cash", "tool": None, "sku": None, "from": 123456, "to": 150000, "within_hours": 6, "text": "현금이 는다"},
            "check": {"metric": "cash", "tool": None, "sku": None, "op": ">=", "value": 120000, "after_hours": 6, "text": "현금 12만 이상"},
            "confidence": 0.6,
            "needs_owner": [],
            "own_tasks": [],
            "next_candidates": [],
            "lessons": [],
        }
        json.dump(
            {
                "proposal": dict(base, **proposal),
                "diagnosis": diagnosis,
                "goal_new": goal_new,
                "files": drafts or {},
            },
            open(fake, "w"),
            ensure_ascii=False,
        )
        entry = [A + "/cycle.py"]
        args = ["--queue"] if queue_only else ["--judge", "fake:" + fake]
        if automatic_queue:
            args = ["--auto-queue"]
        if scheduled:
            entry = ["-c", SCHEDULED_CYCLE_STUB, A, fake]
            args = []
        env = env or self.env
        for name in ("R4META_ROOT", "R4META_STATE"):
            self.assertTrue(Path(env[name]).resolve().is_relative_to(self.tmp), name)
        p = subprocess.run(
            ["/usr/bin/python3", *entry, *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=1200,
        )
        recs = (
            [json.loads(l) for l in open(self.state + "/decisions.jsonl")]
            if os.path.exists(self.state + "/decisions.jsonl")
            else []
        )
        return p, (recs[-1] if recs else None)

    def calls(self):
        p = self.root + "/meta/deploy_calls.jsonl"
        return [json.loads(l) for l in open(p)] if os.path.exists(p) else []

    def go_live(self):
        """What the owner does (LIVE file) plus a finished dry period (9 good dry cycles, the first 25 h ago)."""
        open(self.state + "/LIVE", "w").close()
        with open(self.state + "/decisions.jsonl", "a") as f:
            for i in range(9):
                f.write(
                    json.dumps(
                        {
                            "ts": int(time.time()) - 25 * 3600 + i * 10000,
                            "mode": "dry",
                            "ok": True,
                            "diagnosis": True,
                        }
                    )
                    + "\n"
                )

    QUEUE = {
        "action": "deploy_queue",
        "version": "v1.42b",
        "tools": ["restock", "refund_check"],
    }

    def test_dry_cycle_records_and_deploys_nothing(self):
        before = sha(self.root + "/agent/agent.json")
        p, r = self.cycle(self.QUEUE)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(
            (r["mode"], r["ok"], r["action"], r["version"]),
            ("dry", True, "deploy_queue", "v1.42b"),
        )
        self.assertEqual(
            (r["blocked"], r["check_errors"], r["would_deploy"], r["deployed"]),
            ([], [], True, False),
        )
        self.assertTrue(self.calls() and all("--check" in c for c in self.calls()))
        self.assertEqual(before, sha(self.root + "/agent/agent.json"))
        self.assertFalse(os.path.exists(self.root + "/stage"))
        run = f"{self.state}/runs/{r['run']}"
        for f in (
            "ctx/measure.json",
            "ctx/goal.txt",
            "out/diagnosis.md",
            "out/proposal.json",
            "goal.diff",
            "decision.json",
            "report.md",
        ):
            self.assertTrue(os.path.getsize(f"{run}/{f}") > 0, f)
        tests = json.load(open(run + "/decision.json"))["tests"]
        self.assertEqual(
            {t: x["pass"] for t, x in tests.items()},
            {"restock": True, "refund_check": True},
        )
        self.assertEqual(r["replay"]["status"], "skipped")
        self.assertEqual(
            r["replay"]["tools"],
            {tool: {"status": "skipped", "reason": "no replayable historical input"} for tool in tests},
        )
        self.assertIn("dry-run", open(self.state + "/latest.md").read())
        self.assertIn("## 하네스 효율", open(self.state + "/latest.md").read())
        self.assertFalse(
            any(
                os.path.exists(f"{run}/ctx/{x}")
                for x in ("shop_wallet.key", "buyer_wallet.key", ".kit", "secrets")
            )
        )

    def test_digest_is_built_and_a_replay_is_not_a_cycle(self):
        p, r = self.cycle({"action": "none"})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        run = f"{self.state}/runs/{r['run']}"
        dg, prompt = open(run + "/ctx/digest.md").read(), open(run + "/prompt.txt").read()
        self.assertTrue(prompt.startswith(open(A + "/prompt.md").read()) and prompt.endswith(dg))
        self.assertLess(len(dg.encode("utf-8")), 6000)
        self.assertIn("## 24 h 경쟁 격차", dg)
        details = open(run + "/ctx/digest_detail.md").read()
        for h in ("## 1. Score", "## 3. Tool audit", "## 5. Deploys, queue", "## 7. Open work", "## 8. Rules and lessons", "## 9. File map"):
            self.assertIn(h, details)
        self.assertNotIn("could not be built", details)
        self.assertIn("Top entry v1.42b", details)
        self.assertEqual((r["digest_chars"], r["prompt_chars"]), (len(dg), len(prompt)))
        self.assertTrue(os.path.isfile(run + "/ctx/reference/round4.md"))
        self.assertFalse(os.path.exists(run + "/ctx/knowledge"))
        # a replay of that run: its own folder, a comparison, and nothing else changes
        lines, calls = open(self.state + "/decisions.jsonl").read(), self.calls()
        latest = open(self.state + "/latest.md").read()
        q = subprocess.run(
            ["/usr/bin/python3", A + "/replay.py", "runs/" + r["run"], "t", "--judge", "fake:" + self.tmp + "/answer.json"],
            env=self.env, capture_output=True, text=True, timeout=600,
        )
        self.assertEqual(q.returncode, 0, q.stdout + q.stderr)
        rp = f"{self.state}/replays/{r['run']}-t"
        cmp_ = open(rp + "/compare.md").read()
        for x in ("input tokens", "commands", "action"):
            self.assertIn(x, cmp_)
        self.assertTrue(os.path.getsize(rp + "/ctx/digest.md") > 0 and os.path.getsize(rp + "/out/diagnosis.md") > 0)
        self.assertEqual(lines, open(self.state + "/decisions.jsonl").read())
        self.assertEqual(latest, open(self.state + "/latest.md").read())
        self.assertEqual(calls, self.calls())
        self.assertEqual(sorted(os.listdir(self.state + "/runs")), [r["run"]])
        q = subprocess.run(["/usr/bin/python3", A + "/replay.py", "runs/" + r["run"], "t", "--recompare"], env=self.env, capture_output=True, text=True, timeout=600)
        self.assertEqual((q.returncode, open(rp + "/compare.md").read()), (0, cmp_), q.stdout + q.stderr)

    def test_cycle_waits_for_the_layer_1_tick(self):
        st = self.root + "/meta/state.jsonl"
        last = json.loads(open(st).read().splitlines()[-1])
        # no tick for this 10-minute slot: the cycle waits its limit (2 s here), uses the old line and says so
        open(st, "w").write(json.dumps(dict(last, ts=int(time.time()) - 700)) + "\n")
        t0 = time.time()
        p, r = self.cycle({"action": "none"}, env=dict(self.env, R4META_STATE_WAIT="2"))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((r["ok"], r["tick"]), (True, {"fresh": False, "waited_s": 2}))
        self.assertGreaterEqual(time.time() - t0, 2)
        run = f"{self.state}/runs/{r['run']}"
        self.assertIn("STALE SCORE: layer 1 had not written the tick due at", open(run + "/ctx/digest.md").read())
        self.assertEqual(json.load(open(run + "/ctx/measure.json"))["tick_wait"]["limit_s"], 2)
        # layer 1 writes its line 1 s after the cycle starts: the cycle reads that line
        open(st, "w").write(json.dumps(dict(last, ts=int(time.time()) - 700, cash=111)) + "\n")
        w = subprocess.Popen(["/usr/bin/python3", "-c", "import json,sys,time; time.sleep(1); open(sys.argv[1],'a').write(json.dumps(dict(json.loads(sys.argv[2]), ts=int(time.time()), cash=222)) + chr(10))", st, json.dumps(last)])
        p, r = self.cycle({"action": "none"}, env=dict(self.env, R4META_STATE_WAIT="30"))
        w.wait()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(r["tick"]["fresh"] and 1 <= r["tick"]["waited_s"] <= 10, r["tick"])
        run = f"{self.state}/runs/{r['run']}"
        self.assertEqual(json.load(open(run + "/ctx/check.json"))["state_last"]["cash"], 222)
        self.assertNotIn("STALE SCORE", open(run + "/ctx/digest.md").read())

    def test_dry_blocks_a_goal_over_the_limits(self):
        g = G.replace("승인 목록에 없는 송금.", "", 1).replace(
            "pay_limit 30000", "pay_limit 900000", 1
        )
        p, r = self.cycle({"action": "deploy_new"}, goal_new=g)
        self.assertTrue({"dont_section", "money_or_kit"} <= set(r["blocked"]), r)
        self.assertEqual((r["would_deploy"], r["deployed"]), (False, False))
        self.assertTrue(os.path.getsize(self.state + "/needs_owner.jsonl") > 0)

    def test_failing_tool_test_blocks(self):
        g = G.replace("ls = ls[-8:]; sc = g('score'", "ls = ls[-9:]; sc = g('score'", 1)
        self.assertEqual(L.changed_tools(G, g), ["memo"])
        self.go_live()
        p, r = self.cycle({"action": "deploy_new", "tools": ["memo"]}, goal_new=g)
        self.assertEqual(
            (r["mode"], r["blocked"], r["would_deploy"], r["deployed"]),
            ("live", ["block_test"], False, False),
            r,
        )
        self.assertTrue(all("--check" in c for c in self.calls()))

    def record_memo_replay(self):
        logs = self.state + "/runs/20000101-0000/ctx/logs"
        os.makedirs(logs)
        row = {
            "action": "memo",
            "ts": 1796290000,
            "args": {"fixture": {"lessons": ["historical lesson"], "review": 0}},
            "observation": '{"ok": true}',
        }
        with open(logs + "/react_3h.jsonl", "w") as f:
            f.write(json.dumps(row) + "\n")

    def test_live_deploy_blocks_a_replay_output_difference(self):
        self.record_memo_replay()
        self.go_live()
        goal = G.replace("return {'notes': out}", "return {'notes': out, 'extra': True}", 1)
        p, r = self.cycle({"action": "deploy_new", "tools": ["memo"]}, goal_new=goal)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((r["blocked"], r["would_deploy"], r["deployed"]), (["replay"], False, False), r)
        replay = r["replay"]["tools"]["memo"]
        self.assertEqual((replay["status"], replay["differences"], replay["violations"]), ("failed", 1, 0), replay)
        self.assertTrue(all("--check" in call for call in self.calls()))

    def test_live_deploy_blocks_a_replay_permission_violation(self):
        self.record_memo_replay()
        self.go_live()
        goal = G.replace(
            "    return {'notes': out}",
            "    if 'historical lesson' in ls:\n"
            "        try: open('unexpected.txt', 'w').close()\n"
            "        except PermissionError: pass\n"
            "    return {'notes': out}",
            1,
        )
        p, r = self.cycle({"action": "deploy_new", "tools": ["memo"]}, goal_new=goal)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((r["blocked"], r["would_deploy"], r["deployed"]), (["replay"], False, False), r)
        replay = r["replay"]["tools"]["memo"]
        self.assertEqual((replay["status"], replay["differences"], replay["violations"]), ("failed", 0, 1), replay)
        self.assertTrue(all("--check" in call for call in self.calls()))

    def test_live_deploy_passes_an_equal_replay(self):
        self.record_memo_replay()
        self.go_live()
        goal = G.replace("return {'notes': out}", "return {'notes': str(out)}", 1)
        p, r = self.cycle({"action": "deploy_new", "tools": ["memo"]}, goal_new=goal)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((r["blocked"], r["would_deploy"], r["deployed"]), ([], True, True), r)
        replay = r["replay"]["tools"]["memo"]
        self.assertEqual((replay["status"], replay["differences"], replay["violations"]), ("passed", 0, 0), replay)
        self.assertEqual([("--check" in call) for call in self.calls()], [True, False])

    def test_live_deploy_records_prose_only_replay_skip(self):
        self.go_live()
        goal = G.replace("실행마다 sleep 직전에 부른다.", "실행마다 sleep 직전에 부른다. 짧게 쓴다.", 1)
        p, r = self.cycle({"action": "deploy_new"}, goal_new=goal)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((r["blocked"], r["would_deploy"], r["deployed"]), ([], True, True), r)
        self.assertEqual(r["replay"], {"status": "skipped", "reason": "no tool block changed", "tools": {}})

    def test_live_file_alone_is_not_enough(self):
        open(self.state + "/LIVE", "w").close()
        p, r = self.cycle(self.QUEUE)
        self.assertEqual(
            (r["mode"], r["would_deploy"], r["deployed"]), ("dry", True, False)
        )
        self.assertTrue(all("--check" in c for c in self.calls()))

    def test_stop_file(self):
        open(self.state + "/STOP", "w").close()
        self.go_live()
        p, r = self.cycle(self.QUEUE)
        self.assertEqual(p.returncode, 0)
        self.assertIn("STOP", p.stdout)
        self.assertEqual(self.calls(), [])
        self.assertEqual(os.listdir(self.state + "/runs"), [])

    def test_live_deploy_on_the_fake_shop(self):
        self.go_live()
        p, r = self.cycle(self.QUEUE)
        self.assertEqual(
            (r["mode"], r["would_deploy"], r["deployed"]),
            ("live", True, True),
            p.stdout + p.stderr,
        )
        calls = self.calls()
        self.assertEqual([("--check" in c) for c in calls], [True, False])
        self.assertEqual(calls[1][0], "v1.42b")
        args = calls[1][2:]
        i = args.index("--by")  # who used the slot, written to deploys.json
        self.assertEqual(args[i + 1], "meta-agent")
        self.assertEqual(
            sorted(args[:i] + args[i + 2:]), ["refund_check", "restock"]
        )  # no --hold: the queue entry has none
        self.assertEqual(
            json.load(open(self.root + "/agent/agent.json"))["goal"],
            json.load(open(FIX + "/drafts/agent.v1.42b.json"))["goal"],
        )
        self.assertEqual(len(json.load(open(self.state + "/own.json"))["deploys"]), 1)
        self.assertEqual(
            json.load(open(self.state + "/queue.json"))["entries"][0]["status"],
            "deployed",
        )
        # The new decision waits for the earlier deployment's health check.
        p, r = self.cycle(
            {"action": "deploy_new"},
            goal_new=json.load(open(self.root + "/agent/agent.json"))["goal"].replace(
                "실행마다 sleep 직전에 부른다.",
                "실행마다 sleep 직전에 부른다. 짧게 쓴다.",
                1,
            ),
        )
        self.assertIn("one_at_a_time", r["blocked"])
        self.assertNotIn("deploy_rate", r["blocked"])
        self.assertEqual(len([c for c in self.calls() if "--check" not in c]), 1)

    def test_live_blocked_in_supply_window(self):
        self.go_live()
        env = dict(self.env, R4META_RESTOCK=json.dumps({"open": True, "opens_at": 0}))
        p, r = self.cycle(self.QUEUE, env=env)
        self.assertEqual(
            (r["mode"], r["blocked"], r["deployed"]), ("live", ["supply_window"], False)
        )
        self.assertTrue(all("--check" in c for c in self.calls()))

    def test_scheduled_cycle_records_diagnosis_when_automatic_queue_is_ready(self):
        self.go_live()
        p, rec = self.cycle({"action": "none"}, scheduled=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(rec["queue_only"])
        self.assertFalse(rec["automatic_queue"])
        self.assertTrue(rec["diagnosis"])
        self.assertEqual(self.calls(), [])

    def test_queue_only_publishes_economics(self):
        self.go_live()
        Path(self.state, "queue.json").write_text('{"entries": []}')
        path = Path(self.root, "meta", "measure_canned.json")
        measure = json.loads(path.read_text())
        end = measure["ts"]
        economics = {"start": end - 86400, "end": end, "products": [{"sku": "rice-5kg"}]}
        measure["economics"] = economics
        path.write_text(json.dumps(measure))
        dest = Path(self.root, "agent", "data", "economics.json")
        dest.write_text(json.dumps(dict(economics, products=[{"sku": "old"}])))
        original_inode = dest.stat().st_ino

        p, rec = self.cycle({}, queue_only=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(rec["queue_only"])
        self.assertTrue(rec["economics_published"])
        self.assertEqual(json.loads(dest.read_text()), economics)
        self.assertNotEqual(dest.stat().st_ino, original_inode)

    def test_queue_only_runs_preflight_and_deploys_without_model_judgment(self):
        self.go_live()
        p, rec = self.cycle({}, queue_only=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((rec["diagnosis"], rec["deployed"], rec["version"]), (False, True, "v1.42b"))
        self.assertEqual(["--check" in call for call in self.calls()], [True, False])

    def test_automatic_tick_deploys_an_error_fix_before_a_ready_structural_fix(self):
        self.go_live()
        bases = [hashlib.sha256(G.encode()).hexdigest()]
        rows = [
            dict(version="v1.43", structural_fix=True),
            dict(version="v1.44", error_fix=True, requires={"kept": "v1.42"}),
        ]
        goal = G.replace("실행마다 sleep 직전에 부른다.", "실행마다 sleep 직전에 부른다. 짧게 쓴다.", 1)
        self.assertNotEqual(goal, G)
        for row in rows:
            row.update(draft_by="orca", draft=f"drafts/{row['version']}.json", bases=bases)
            Path(self.state, row["draft"]).write_text(json.dumps(dict(LIVE, goal=goal)))
        Path(self.state, "queue.json").write_text(json.dumps({"entries": rows}))

        p, rec = self.cycle({}, automatic_queue=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(rec["automatic_queue"])
        self.assertTrue(rec["deployed"], rec)
        self.assertEqual(rec["version"], "v1.44")
        for call in self.calls():
            self.assertEqual(call[0], "v1.44")
            self.assertTrue(json.loads(call[call.index("--meta-decision") + 1])["automatic_queue"])
        remaining = json.loads(Path(self.state, "queue.json").read_text())["entries"]
        self.assertEqual([row.get("status", "queued") for row in remaining], ["queued", "deployed"])

    def test_queue_only_waits_for_minimum_gap_except_marked_error_fix(self):
        self.go_live()
        path = Path(self.root, "meta", "deploys.json")
        deploys = json.loads(path.read_text())
        recent = dict(version="v1.99", status="kept", ts=time.time() - 600, by="orca")
        path.write_text(json.dumps(deploys + [recent]))
        _, blocked = self.cycle({}, queue_only=True)
        self.assertIn("deploy_rate", blocked["blocked"])
        self.assertFalse(blocked["deployed"])

        queue_path = Path(self.state, "queue.json")
        queue = json.loads(queue_path.read_text())
        queue["entries"][0]["error_fix"] = True
        queue_path.write_text(json.dumps(queue))
        _, allowed = self.cycle({}, queue_only=True)
        self.assertTrue(allowed["deployed"], allowed)

    def supply_env(self, **window):
        return dict(self.env, R4META_RESTOCK=json.dumps(window))

    def deferred(self):
        return json.loads(Path(self.state, "deferred_deploy.json").read_text())

    def defer_fix(self, check_errors=(), *, open_window=True, tools=None):
        self.go_live()
        if check_errors:
            Path(self.root, "meta", "deploy_check_errors.json").write_text(json.dumps([check_errors]))
        goal = G.replace("실행마다 sleep 직전에 부른다.", "실행마다 sleep 직전에 부른다. 짧게 쓴다.", 1)
        return self.cycle({"action": "deploy_new", "tools": tools or []}, goal_new=goal,
                          env=self.supply_env(open=open_window, opens_at=time.time() + 1200))

    def test_selected_queue_entry_is_preserved_when_supply_is_imminent(self):
        self.go_live()
        p, r = self.cycle(self.QUEUE, env=self.supply_env(open=False, opens_at=time.time() + 45))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(r["deferred"], r)
        self.assertFalse(r["deployed"])
        self.assertEqual(self.deferred()["entry"]["version"], r["version"])

    def test_minutes_dispatch_the_same_draft_only_after_the_full_buffer(self):
        p, r = self.defer_fix()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((r["action"], r["deferred"], r["deployed"]), ("deploy_new", True, False))
        self.assertEqual(r["replay"]["status"], "skipped")
        self.assertEqual(len(self.calls()), 1)
        for age in (0, 85, 100, 150):
            env = self.supply_env(open=False, opens_at=time.time() + 1200, closes_at=time.time() - age)
            tick, _ = self.cycle({}, env=env, automatic_queue=True)
            self.assertEqual(tick.returncode, 0, tick.stdout + tick.stderr)
            self.assertEqual(len(self.calls()), 1 if age < 90 else 3)
        self.assertEqual(self.deferred()["status"], "dispatched")
        for call in self.calls()[1:]:
            self.assertEqual(call[0], r["version"])
            self.assertEqual(json.loads(call[call.index("--meta-decision") + 1])["run"], r["run"])
        installed = json.loads(Path(self.root, "agent", "agent.json").read_text())
        self.assertEqual(installed, self.deferred()["draft"])

    def test_timing_only_preflight_error_enters_the_queue(self):
        p, r = self.defer_fix(["supply window open or opening within 90 s"], open_window=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(r["deferred"])
        self.assertEqual(self.deferred()["status"], "queued")

    def test_content_and_preflight_errors_do_not_enter_the_queue(self):
        p, r = self.defer_fix(["the tool check failed"], tools=["memo"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(set(r["blocked"]), {"tools", "supply_window"})
        self.assertFalse(r["deferred"])
        self.assertFalse(Path(self.state, "deferred_deploy.json").exists())

    def test_offline_replay_failure_does_not_enter_the_queue(self):
        self.go_live()
        self.record_memo_replay()
        goal = G.replace("return {'notes': out}", "return {'notes': out, 'extra': True}", 1)
        p, r = self.cycle({"action": "deploy_new", "tools": ["memo"]}, goal_new=goal,
                          env=self.supply_env(open=True, opens_at=time.time() - 20))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(set(r["blocked"]), {"replay", "supply_window"})
        self.assertFalse(r["deferred"])
        self.assertEqual(len(self.calls()), 1)

    def test_delayed_decision_is_stale_after_a_new_deployment(self):
        _, r = self.defer_fix()
        self.assertTrue(r["deferred"])
        deps = Path(self.root, "meta", "deploys.json")
        deps.write_text(json.dumps(json.loads(deps.read_text()) + [
            {"version": "v1.99", "status": "watch", "ts": int(time.time())},
        ]))
        p, _ = self.cycle({}, automatic_queue=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.deferred()["status"], "stale")
        self.assertEqual(len(self.calls()), 1)

    def test_stop_keeps_auto_tick_from_dispatching(self):
        _, r = self.defer_fix()
        self.assertTrue(r["deferred"])
        Path(self.state, "STOP").touch()
        p, _ = self.cycle({}, automatic_queue=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.deferred()["status"], "queued")
        self.assertEqual(len(self.calls()), 1)

    def test_rollback_dry_then_live(self):
        deps = self.deploys + [
            {
                "version": "v1.42b",
                "ts": int(time.time()) - 7000,
                "status": "kept",
                "prev": "v1.42",
            }
        ]
        json.dump(deps, open(self.root + "/meta/deploys.json", "w"))
        p, r = self.cycle(
            {"action": "rollback", "version": "v1.42b", "reason": "가격이 틀림(시험)"}
        )
        self.assertEqual(
            (r["mode"], r["action"], r["blocked"]), ("dry", "rollback", [])
        )
        self.assertFalse(os.path.exists(self.root + "/meta/restart_calls.jsonl"))
        p, r = self.cycle({"action": "rollback", "version": "v1.41r", "reason": "시험"})
        self.assertEqual(r["blocked"], ["rollback"])
        self.go_live()
        p, r = self.cycle(
            {"action": "rollback", "version": "v1.42b", "reason": "가격이 틀림(시험)"}
        )
        self.assertEqual((r["mode"], r["blocked"]), ("live", []), p.stdout + p.stderr)
        self.assertEqual(
            [json.loads(l) for l in open(self.root + "/meta/restart_calls.jsonl")],
            [self.root + "/meta/snap/v1.42"],
        )
        self.assertEqual(
            json.load(open(self.root + "/meta/deploys.json"))[-1]["status"],
            "rolled_back",
        )
        p, r = self.cycle(
            {"action": "rollback", "version": "v1.42", "reason": "시험"}
        )  # a second rollback within 24 h
        self.assertIn("rollback", r["blocked"])
        self.assertEqual(
            len(open(self.root + "/meta/restart_calls.jsonl").readlines()), 1
        )

    def test_owner_items_are_classified_and_the_decision_record_is_kept(self):
        p, r = self.cycle({
            "action": "none",
            "needs_owner": [
                {"item": "환불 r9 300 승인이 필요하다", "kind": "money", "basis": "돈이 나가는 일"},
                {"item": "v1.42b 초안의 테스트를 고쳐야 한다", "kind": "draft", "basis": "초안 수정"},
                "16:42 송금을 장부와 대조해야 한다",
            ],
            "own_tasks": [{"task": "restock 실패 3건 원인 확인", "when": "done", "result": "3건 모두 시간 초과"}],
            "check": {"metric": "rank", "tool": None, "sku": None, "op": "<=", "value": 7, "after_hours": 3, "text": "순위 7위 이내"},
        })
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(r["needs_owner"], [{"item": "환불 r9 300 승인이 필요하다", "kind": "money", "basis": "돈이 나가는 일"}])
        self.assertEqual(r["owner_moved"], 2)
        self.assertEqual([(t["when"], bool(t.get("moved_by_code"))) for t in r["own_tasks"]], [("done", False), ("next_cycle", True), ("next_cycle", True)])
        chk = r["decision"]["check"]
        self.assertEqual((chk["metric"], chk["baseline"], chk["after_hours"], chk["at"]), ("rank", 7, 6, r["ts"] + 6 * 3600))
        self.assertEqual((len(r["decision"]["alternatives"]), r["decision"]["confidence"], r["metrics"]["cash"]), (2, 0.6, 123456))
        self.assertTrue(len(r["record_gaps"]) == 1 and r["record_gaps"][0].startswith("adjusted:"))
        owner = json.loads(open(self.state + "/needs_owner.jsonl").readlines()[-1])
        self.assertEqual([x["kind"] for x in owner["items"]], ["money"])
        rep = open(self.state + "/latest.md").read()
        for x in ("[돈] 환불 r9 300 승인", "[이번 주기에 함] restock 실패 3건", "[다음 주기, 코드가 옮김] 16:42 송금", "확인 기준: rank <= 7", "확신도: 0.6"):
            self.assertIn(x, rep)
        self.assertEqual(r["drafts_kept"], 0)
        # the next cycle is told about the tasks that were carried over; a draft it writes is kept for later cycles
        fixed = json.load(open(self.state + "/drafts/agent.v1.42b.json"))["goal"] + "\n# 고친 초안\n"
        p, r2 = self.cycle({"action": "none"}, drafts={"draft.v1.42b.goal.txt": fixed, "draft.bad name!.goal.txt": "no", "notes.txt": "no"})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        dg = open(f"{self.state}/runs/{r2['run']}/ctx/digest_detail.md").read()
        self.assertIn("v1.42b 초안의 테스트를 고쳐야 한다", dg.split("## 7. Open work")[1].split("## 8.")[0])
        self.assertIn("no_change 1", dg)
        self.assertNotIn("Checks still waiting", dg)
        self.assertNotIn("corrected draft of", dg)
        self.assertEqual((r2["drafts_kept"], sorted(os.listdir(self.state + "/own_drafts"))), (1, ["draft.v1.42b.goal.txt", "index.json"]))
        before = (sha(self.state + "/queue.json"), sha(self.state + "/drafts/agent.v1.42b.json"))
        p, r3 = self.cycle({"action": "none"})
        run = f"{self.state}/runs/{r3['run']}"
        self.assertFalse(os.path.exists(run + "/ctx/history/own.draft.v1.42b.goal.txt"))
        self.assertEqual(open(self.state + "/own_drafts/draft.v1.42b.goal.txt").read(), fixed)
        self.assertEqual(sorted(os.listdir(run + "/ctx/queue")), ["v1.42b.goal.txt"])
        dg = open(run + "/ctx/digest_detail.md").read()
        self.assertIn(f"corrected draft of v1.42b that you wrote in cycle {r2['run']}", dg)
        self.assertIn("do not write the draft again", dg)
        self.assertIn("The program checked it in its own jail: limits dont_section; tool tests: refund_check pass, restock pass.", dg)  # the appended line lands in the DON'T section
        self.assertTrue(json.load(open(run + "/ctx/kit/env.json"))["python"].endswith("/bin/python"))
        self.assertEqual(before, (sha(self.state + "/queue.json"), sha(self.state + "/drafts/agent.v1.42b.json")))  # the queue is not touched
        # once the queue's copy is that text, there is nothing left to carry
        d = json.load(open(self.state + "/drafts/agent.v1.42b.json"))
        json.dump(dict(d, goal=fixed), open(self.state + "/drafts/agent.v1.42b.json", "w"), ensure_ascii=False)
        p, r4 = self.cycle({"action": "none"})
        self.assertNotIn("corrected draft of", open(f"{self.state}/runs/{r4['run']}/ctx/digest_detail.md").read())

    def test_a_deploy_without_a_complete_record_is_dropped(self):
        p, r = self.cycle(dict(self.QUEUE, alternatives=[{"option": "하나뿐", "why_not": "이유"}]))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((r["action"], r["blocked"], r["would_deploy"], r["deployed"]), ("deploy_queue", ["decision_record"], False, False))
        self.assertIn("2 are required", " ".join(r["record_gaps"]))

    def test_no_change_decisions_are_counted_by_source(self):
        now = int(time.time())
        t0 = now - 6 * 3600 - 120
        rec = lambda metric, op, value, **k: dict({
            "ts": t0, "kst": time.strftime("%Y-%m-%d %H:%M", time.localtime(t0)), "run": "old", "mode": "dry", "ok": True, "diagnosis": True,
            "action": "none", "version": None,
            "decision": {"alternatives": [], "expected": {"metric": metric, "from": 1, "to": 2, "within_hours": 6},
                         "check": {"metric": metric, "op": op, "value": value, "after_hours": 6, "baseline": 100000, "at": t0 + 6 * 3600, "text": "기준"},
                         "confidence": 0.7}}, **k)
        with open(self.state + "/decisions.jsonl", "w") as f:
            for d in (rec("cash", ">=", 120000), rec("rank", "<=", 5, ts=t0 + 1), rec("cash", ">=", 1, ts=t0 + 2, action="deploy_queue", version="v1.42b"),
                      rec("cash", ">=", 1, ts=now - 3600, decision=dict(rec("cash", ">=", 1)["decision"], check=dict(rec("cash", ">=", 1)["decision"]["check"], at=now + 5 * 3600)))):
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
        os.makedirs(self.state + "/peer/orca")
        block = {"decided_at": t0, "action": "none", "version": None, "deployed": False,
                 "alternatives": [{"option": "a", "why_not": "b"}, {"option": "c", "why_not": "d"}],
                 "expected": {"metric": "cash", "tool": None, "sku": None, "from": 100000, "to": 900000, "within_hours": 6, "text": "현금"},
                 "check": {"metric": "cash", "tool": None, "sku": None, "op": ">=", "value": 900000, "after_hours": 6, "baseline": 100000, "text": "현금 90만 이상"},
                 "confidence": 0.9}
        name = time.strftime("%Y%m%d-%H%M", time.localtime(t0)) + ".diagnosis.md"
        with open(f"{self.state}/peer/orca/{name}", "w") as f:
            f.write("## 진단\n\n```decision\n" + json.dumps(block, ensure_ascii=False) + "\n```\n")
        bare = time.strftime("%Y%m%d-%H%M", time.localtime(t0 - 10800)) + ".diagnosis.md"
        with open(f"{self.state}/peer/orca/{bare}", "w") as f:
            f.write("## 진단\n\n결정 칸 없음\n")
        p, r = self.cycle({"action": "none"})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        scored = [json.loads(l) for l in open(self.state + "/decisions_scored.jsonl")]
        self.assertEqual(sorted((s["source"], s["verdict"]) for s in scored),
                         [("labpc", "no_change")] * 3 + [("orca", "no_change")])
        self.assertEqual(len(r["scored"]), 4)
        dg = open(f"{self.state}/runs/{r['run']}/ctx/digest_detail.md").read()
        for x in ("labpc, 0 deployments: 맞음 0, 틀림 0, 겹침 0, 판단 불가 0. no_change 3",
                  "orca, 0 deployments: 맞음 0, 틀림 0, 겹침 0, 판단 불가 0. no_change 1"):
            self.assertIn(x, dg)
        # The next cycle only sees the previous cycle's new no-change record.
        p, r = self.cycle({"action": "none"})
        self.assertEqual(len(r["scored"]), 1)

    def test_no_diagnosis_is_a_failed_cycle(self):
        p, r = self.cycle(self.QUEUE, diagnosis="")
        self.assertEqual((p.returncode, r["ok"], r.get("diagnosis")), (1, False, None))
        self.assertEqual(self.calls(), [])

    def test_bad_answer_is_a_failed_cycle(self):
        fake = self.tmp + "/bad.json"
        open(fake, "w").write("not json")
        p = subprocess.run(
            ["/usr/bin/python3", A + "/cycle.py", "--judge", "fake:" + fake],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=600,
        )
        r = json.loads(open(self.state + "/decisions.jsonl").readlines()[-1])
        self.assertEqual((p.returncode, r["ok"]), (1, False))
        self.assertEqual(self.calls(), [])
        p, r = self.cycle({"action": "send_money", "version": "v9"})
        self.assertEqual(
            (r["action"], r["blocked"], r["would_deploy"]),
            ("none", ["proposal"], False),
        )

    # ---------------------------------------------------------------- autonomy casebook fixes 3 and 4 (2026-12-03)

    def test_queue_ops_reorder_supersede_candidate_and_refusals(self):
        q = json.load(open(self.state + "/queue.json"))
        queued = [e["version"] for e in q["entries"] if e.get("status", "queued") == "queued"]
        ops = [
            {"op": "reorder", "order": list(reversed(queued))},
            {"op": "supersede", "version": queued[-1], "why": "다른 배포에 합쳐져 더는 해당하지 않는다"},
            {"op": "candidate", "text": "시험 후보 한 줄입니다"},
            {"op": "reorder", "order": queued[:1]},
            {"op": "draft", "version": queued[0]},
            {"op": "deny", "version": "v1.45b"},
        ]
        p, r = self.cycle({"action": "none"}, drafts={"queue_ops.json": json.dumps(ops)})
        self.assertTrue(r["ok"], p.stderr[-800:])
        self.assertEqual([x["ok"] for x in r["queue_ops"]], [True, True, True, False, False, False])
        q2 = json.load(open(self.state + "/queue.json"))
        self.assertEqual([e["version"] for e in q2["entries"] if e.get("status", "queued") == "queued"], list(reversed(queued))[1:])
        sup = next(e for e in q2["entries"] if e["version"] == queued[-1])
        self.assertEqual((sup["status"], sup["superseded_by"]), ("superseded", "meta-agent"))
        self.assertTrue(q2["candidates"][-1].startswith("시험 후보"))
        self.assertEqual(q2["deny"], q["deny"])
        self.assertTrue(os.path.isfile(self.state + "/queue_view.md"))
        self.assertEqual(len(open(self.state + "/queue_log.jsonl").readlines()), 1)

    def test_queue_draft_enters_only_after_the_programs_check(self):
        small = "메타 에이전트 시험 문장.\n" + G
        import limits as LL
        sd = LL.blocks(G)["shop_desk"]["logic"]
        big = G.replace(sd, sd.rstrip("\n") + "\n# changed by the model\n", 1)  # shop_desk code: owner drafts only
        ops = [{"op": "draft", "version": "v1.43z", "new": True, "what": "시험 초안"},
               {"op": "draft", "version": "v1.43y", "new": True, "what": "shop_desk 코드를 바꾼 초안"}]
        p, r = self.cycle({"action": "none"}, drafts={"queue_ops.json": json.dumps(ops),
                                                      "draft.v1.43z.goal.txt": small, "draft.v1.43y.goal.txt": big})
        self.assertTrue(r["ok"], p.stderr[-800:])
        self.assertEqual([x["ok"] for x in r["queue_ops"]], [True, False], r["queue_ops"])
        self.assertIn("protected_tool", json.dumps(r["queue_ops"][1], ensure_ascii=False) + str(r["queue_ops"][1].get("why")))
        q = json.load(open(self.state + "/queue.json"))
        e = next(e for e in q["entries"] if e["version"] == "v1.43z")
        self.assertEqual((e["status"], e["draft_by"], e["hold_hours"], e["requires"], e["tools"]), ("queued", "meta-agent", 0, {}, []))
        self.assertEqual(json.load(open(self.state + "/" + e["draft"]))["goal"], small)
        self.assertEqual(e["bases"], [hashlib.sha256(G.encode()).hexdigest()])
        # a deploy of a model-written queue entry is checked with the model's limits
        import cycle as C
        top = dict(e, requires={})
        qq = {"entries": [top], "deny": []}
        dec = C.decide({"action": "deploy_queue", "version": "v1.43z", "tools": [], "hold_hours": 0, "reason": "", "summary": [], "needs_owner": []},
                       None, LIVE, qq, {"v1.43z": dict(LIVE, goal=big)}, [{"version": "v1.42", "ts": 1, "status": "kept"}],
                       time.time(), {"open": False, "opens_at": time.time() + 3000}, {}, TOOLS, [], {"deploys": [], "rollbacks": []}, set())
        self.assertTrue(dec["authored"])
        self.assertIn("protected_tool", [c for c, _ in dec["violations"]])

    def test_new_candidate_reaches_the_next_digest_and_can_be_drafted(self):
        queue_path = Path(self.state, "queue.json")
        queue = json.loads(queue_path.read_text())
        queue["candidates"] = [f"이전 후보 {i}" for i in range(6)]
        queue_path.write_text(json.dumps(queue))
        candidate = "가격 위치를 바꿀 후보 품목을 집계한다"
        _, first = self.cycle({"action": "none"}, drafts={
            "queue_ops.json": json.dumps([{"op": "candidate", "text": candidate}]),
        })
        self.assertTrue(first["queue_ops"][0]["ok"])
        version = "v1.43z"
        _, second = self.cycle({"action": "none"}, drafts={
            "queue_ops.json": json.dumps([{"op": "draft", "version": version, "new": True, "what": candidate}]),
            f"draft.{version}.goal.txt": "메타 에이전트 시험 문장.\n" + G,
        })
        digest = Path(self.state, "runs", second["run"], "ctx", "digest.md").read_text()
        self.assertIn(candidate, digest)
        self.assertNotIn("이전 후보 0", digest)
        self.assertTrue(second["queue_ops"][0]["ok"])

    def queue_without_draft(self, requires=None):
        queue_path = self.state + "/queue.json"
        queue = json.load(open(queue_path))
        top = L.queue_top(queue)
        top.update(draft=None, what="첫 초안 전체 요구사항입니다. " * 50,
                   hold_hours=6, requires=requires or {})
        json.dump(queue, open(queue_path, "w"))
        return queue, top

    def test_first_queue_draft_is_checked_before_same_cycle_deploy_decision(self):
        queue, top = self.queue_without_draft()
        version = top["version"]
        goal = "메타 에이전트 시험 문장.\n" + G
        op = {"op": "draft", "version": version, "what": "짧은 요약"}
        p, rec = self.cycle({"action": "deploy_queue", "version": version}, drafts={
            "queue_ops.json": json.dumps([op]), f"draft.{version}.goal.txt": goal,
        })
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        self.assertEqual((rec["authored"], rec["would_deploy"], rec["deployed"]), (True, True, False))
        self.assertTrue(rec["queue_draft"]["written"])
        self.assertTrue(rec["queue_draft"]["queued"])
        self.assertEqual(rec["hold"], 6)
        self.assertEqual([call[0] for call in self.calls()], [version])
        self.assertIn("--check", self.calls()[0])
        updated = json.load(open(self.state + "/queue.json"))
        entry = L.queue_top(updated)
        self.assertEqual((entry["what"], updated["deny"]), (top["what"], queue["deny"]))
        self.assertEqual(entry["draft_by"], "meta-agent")
        self.assertEqual(json.load(open(self.state + "/" + entry["draft"]))["goal"], goal)

    def test_first_queue_draft_does_not_override_requires(self):
        _, top = self.queue_without_draft({"kept": "v1.99"})
        version = top["version"]
        p, rec = self.cycle({"action": "deploy_queue", "version": version}, drafts={
            "queue_ops.json": json.dumps([{"op": "draft", "version": version}]),
            f"draft.{version}.goal.txt": "메타 에이전트 시험 문장.\n" + G,
        })
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        self.assertTrue(rec["queue_draft"]["queued"])
        self.assertFalse(rec["would_deploy"])
        self.assertIn("queue", rec["blocked"])
        self.assertEqual(L.queue_top(json.load(open(self.state + "/queue.json")))["requires"], top["requires"])

    def test_missing_first_draft_records_model_reason(self):
        _, top = self.queue_without_draft()
        reason = "SKU별 견적 근거가 없어 재입고 초안을 작성하지 않았습니다."
        p, rec = self.cycle({"action": "none", "reason": reason})
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        draft = rec["queue_draft"]
        self.assertEqual((draft["version"], draft["written"], draft["queued"]), (top["version"], False, False))
        self.assertIn(reason, draft["reason"])

    def test_first_draft_precheck_and_queue_op_apply_the_same_block_limit(self):
        _, top = self.queue_without_draft()
        version = top["version"]
        restock = L.blocks(G)["restock"]
        size = len(restock["logic"]) + len(restock["test"])
        cap = max(L.BLOCK_MAX_CHARS, int(size * 1.01))
        self.assertLess(cap, L.BLOCK_HARD_MAX)
        padded = restock["logic"].rstrip("\n") + "\n# " + "x" * (cap - size + 1) + "\n"
        goal = G.replace(restock["logic"].rstrip("\n"), padded.rstrip("\n"), 1)
        p, rec = self.cycle({"action": "deploy_queue", "version": version, "tools": ["restock"]}, drafts={
            "queue_ops.json": json.dumps([{"op": "draft", "version": version}]),
            f"draft.{version}.goal.txt": goal,
        })
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        self.assertTrue(rec["queue_draft"]["written"])
        self.assertFalse(rec["queue_draft"]["queued"])
        self.assertIn(f"limit {cap}", rec["queue_draft"]["reason"])
        self.assertEqual(self.calls(), [])
        run = f"{self.state}/runs/{rec['run']}"
        precheck = subprocess.run(
            [sys.executable, A + "/precheck.py", "ctx", f"out/draft.{version}.goal.txt",
             "out/precheck-test", "--as-queue"],
            cwd=run, capture_output=True, text=True, env=self.env,
        )
        self.assertEqual(precheck.returncode, 1, precheck.stdout + precheck.stderr)
        self.assertIn(f"limit {cap}", precheck.stdout)

    def selffix_env(self):
        code = self.tmp + "/code"
        os.makedirs(code + "/tests")
        for f in os.listdir(A):
            if f.endswith(".py"):
                shutil.copy(f"{A}/{f}", f"{code}/{f}")
        shutil.copy(os.path.dirname(A) + "/measure.py", code + "/measure.py")  # the real one; the fake root has a stub
        return code, dict(self.env, R4META_CODE=code, R4META_SELFFIX_MEASURE=code + "/measure.py")

    def test_validated_selffix_requires_orca_installation(self):
        code, env = self.selffix_env()
        old = open(A + "/digest.py").read()
        new = old + "\n\ndef selffix_probe():\n    return 41 + 1\n"
        test = "import unittest\nimport digest\n\n\nclass Probe(unittest.TestCase):\n    def test_probe(self):\n        self.assertEqual(digest.selffix_probe(), 42)\n"
        p, r = self.cycle({"action": "none"}, env=env, drafts={"selffix.digest.py": new, "selffix.test_probe.py": test,
                                                                "selffix.why.md": "시험: 새 함수가 없어서 숫자가 틀린 경우를 흉내 낸다."})
        self.assertTrue(r["ok"], p.stderr[-800:])
        self.assertFalse(r["selffix"]["applied"], open(self.state + "/selffix.jsonl").read()[-3000:])
        self.assertIn("Orca installation required", r["selffix"]["why"])
        self.assertTrue(r["selffix"]["old_fails"])
        self.assertEqual(open(code + "/digest.py").read(), old)
        self.assertFalse(os.path.isfile(code + "/tests/test_probe.py"))
        self.assertEqual(open(A + "/digest.py").read(), old)  # the code under test is untouched

    def test_selffix_refusals(self):
        code, env = self.selffix_env()
        old = open(A + "/digest.py").read()
        cases = [
            ({"selffix.digest.py": old + "\nX = 1\n", "selffix.why.md": "이유가 충분히 긴 문장입니다. 시험."}, "no new test"),
            ({"selffix.digest.py": old + "\nimport subprocess\n", "selffix.test_x.py": "import unittest\n",
              "selffix.why.md": "이유가 충분히 긴 문장입니다. 시험."}, "adds ['subprocess']"),
            ({"selffix.digest.py": old + "\nY = 2\n", "selffix.test_y.py": "import unittest\n\n\nclass T(unittest.TestCase):\n    def test(self):\n        pass\n",
              "selffix.why.md": "이유가 충분히 긴 문장입니다. 시험."}, "passes on the old code"),
        ]
        for files, why in cases:
            p, r = self.cycle({"action": "none"}, env=env, drafts=files)
            self.assertTrue(r["ok"], p.stderr[-800:])
            self.assertFalse(r["selffix"]["applied"])
            self.assertIn(why, r["selffix"]["why"])
        self.assertEqual(open(code + "/digest.py").read(), old)


if __name__ == "__main__":
    unittest.main(verbosity=2)
