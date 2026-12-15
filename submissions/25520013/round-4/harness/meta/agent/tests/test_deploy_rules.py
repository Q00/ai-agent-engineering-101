"""deploy.py's rules after the owner's unlock (2026-12-03, "이대로 풀기", Orca item 23), and how a dropped block is
handed to the watchdog. Pure: functions are called on lists and a throwaway folder; no shop, no network, no tmux.

  /usr/bin/python3 -m unittest -v tests.test_deploy_rules        (from the agent folder)

- watch_errs: the newest watched deploy must have passed its 10-minute check; no hold blocks, old or new.
- dropped_blocks: the hashes deploy.py writes into meta/pinned/manifest.json for a block that leaves the goal are the
  ones the watchdog would have read from the goal, so its guard of the installed tool does not change.
- the watchdog's pin_check, given that manifest, puts the expected code back when the shop replaces the tool.
"""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.watchdog_fixture import load_watchdog

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
META = os.path.dirname(A)


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(META, name + ".py")
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


D = load("deploy")
W = load_watchdog()
G = json.load(open(A + "/tests/fixtures/agent.v1.42.json"))["goal"]
NOW = 1796290000


def drop(g, tool):
    m = __import__("re").search(D.BLOCK % (tool, tool), g, __import__("re").S)
    return g[: m.start()] + g[m.end() :]


class QueueReleaseRule(unittest.TestCase):
    def test_reconciles_deployed_predecessor_before_selecting_the_queue_head(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory, "agent")
            root.mkdir()
            candidate = {"version": "v1.100", "status": "queued"}
            (root / "queue.json").write_text(json.dumps({"entries": [{"version": "v1.99"}, candidate]}))
            predecessor = dict(version="v1.99", status="kept", ts=NOW - 10000)
            with patch.object(D, "MD", directory):
                self.assertEqual(D.limits.queue_top(D.queued_releases([predecessor])), candidate)

    def test_automatic_preflight_prefers_first_ready_error_over_structural_head(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory)
            meta, shop = fake / "meta", fake / "shop"
            state = meta / "agent"
            state.mkdir(parents=True)
            shop.mkdir()
            (state / "LIVE").touch()
            (fake / "run.sh").write_text("exec python /foo/market-kit/agent_kit.py run\n")
            payload = json.dumps({"goal": "live goal"})
            (shop / "agent.json").write_text(payload)
            goal_sha = D.sha(b"live goal")
            structural = dict(version="v1.75", structural_fix=True)
            first_error = dict(version="v1.78", error_fix=True, requires={"deployed": "v1.74"})
            second_error = dict(version="v1.79", error_fix=True)
            entries = [structural, first_error, second_error]
            for row in entries:
                row.update(draft_by="orca", draft=row["version"] + ".json", bases=[goal_sha])
                (state / row["draft"]).write_text(payload)
            previous = {"version": "v1.74", "status": "kept", "ts": NOW - 10000}
            (meta / "deploys.json").write_text(json.dumps([previous]))
            decision = dict(base=["v1.74", NOW - 10000], goal_sha=goal_sha, scope={},
                            run="test", queue=True, automatic_queue=True)

            def verdict(entry):
                (state / "queue.json").write_text(json.dumps({"entries": entries}))
                argv = ["deploy.py", entry["version"], str(state / entry["draft"]),
                        "--check", "--by", "meta-agent", "--meta-decision", json.dumps(decision)]
                output = io.StringIO()
                with patch.object(sys, "argv", argv), contextlib.redirect_stdout(output):
                    with self.assertRaises(SystemExit):
                        D.main()
                return json.loads(output.getvalue())["errors"]

            with patch.multiple(D, HOME=directory, AG=str(shop), MD=str(meta)), \
                 patch.object(D.time, "time", return_value=NOW), \
                 patch.object(D, "guard", return_value=[]), \
                 patch.object(D, "stage", return_value=({}, [], [])):
                self.assertEqual(verdict(first_error), [])
                watching = dict(previous, status="watch", evaluation_class="trade",
                                check10_ok_at=NOW - 600)
                (meta / "deploys.json").write_text(json.dumps([watching]))
                self.assertIn("wait for evaluation of v1.74", verdict(first_error))
                first_error["fast"] = True
                self.assertEqual(verdict(first_error), [])
                watching["rollback_deferred_at"] = NOW
                (meta / "deploys.json").write_text(json.dumps([watching]))
                self.assertTrue(any("pending watchdog" in error for error in verdict(first_error)))
                (meta / "deploys.json").write_text(json.dumps([previous]))
                for later in (structural, second_error):
                    self.assertIn("only the top entry v1.78 may be deployed, got " + later["version"],
                                  verdict(later))
                for blocked in (
                    {"requires": {"deployed": "v1.80"}},
                    {"bases": ["wrong base"]},
                ):
                    with self.subTest(blocked=blocked):
                        saved = first_error.copy()
                        first_error.update(blocked)
                        self.assertEqual(verdict(structural), [])
                        self.assertIn("only the top entry v1.75 may be deployed, got v1.78",
                                      verdict(first_error))
                        first_error.update(saved)


class QueueOwnerApproval(unittest.TestCase):
    @patch.object(D, "MD", str(Path(A).parent))
    def test_migrated_restock_and_forum_approvals_validate_the_recorded_hashes(self):
        root = Path(A)
        entries = {row["version"]: row for row in json.loads((root / "queue.json").read_bytes())["entries"]}
        for version in ("v1.66", "v1.67", "v1.68"):
            with self.subTest(version=version):
                entry = entries[version]
                tools = entry["tools"]
                raw = (root / entry["draft"]).read_bytes()
                draft = json.loads(raw)
                approval = D.limits.queue_owner_approval(entry, tools)
                self.assertEqual(approval, entry["owner_approval"])
                self.assertEqual(D.release_approval(raw, entry, version, tools), approval)
                self.assertEqual(D.limits.check_queue_approval(entry, tools, draft), [])
                wrong_hash = dict(entry, owner_approval=dict(approval, sha256="0" * 64))
                self.assertIsNone(D.release_approval(raw, wrong_hash, version, tools))
                self.assertEqual(D.limits.check_queue_approval(wrong_hash, tools, draft)[0][0], "owner_approval")
                if version == "v1.67":
                    modified = raw + b"\n"
                else:
                    draft["_toolsrc"]["restock"]["logic"] += "# different\n"
                    modified = json.dumps(draft, ensure_ascii=False, indent=1).encode()
                self.assertIsNone(D.release_approval(modified, entry, version, tools))
                self.assertIsNone(D.release_approval(raw, entry, "v1.100", tools))
                self.assertIsNone(D.release_approval(raw, entry, version, []))
                renamed = dict(entry, version="v1.100")
                self.assertEqual(D.release_approval(raw, renamed, "v1.100", tools), approval)

    def test_approval_and_queue_preconditions_precede_staging(self):
        root = Path(A)
        entry = next(row for row in json.loads((root / "queue.json").read_bytes())["entries"]
                     if row["version"] == "v1.68")
        raw = (root / entry["draft"]).read_bytes()
        # The operational queue may already mark this historical release deployed.
        entry = dict(entry, status="queued")
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory)
            meta, shop = fake / "meta", fake / "shop"
            queued = meta / "agent" / entry["draft"]
            queued.parent.mkdir(parents=True)
            queued.write_bytes(raw)
            (meta / "agent" / "queue.json").write_text(json.dumps({"entries": [entry]}))
            shop.mkdir()
            (shop / "agent.json").write_text('{"goal": "live goal"}')
            (fake / "run.sh").write_text("exec python /foo/market-kit/agent_kit.py run\n")
            candidate = fake / "candidate.json"
            deps = meta / "deploys.json"

            def verdict(data):
                candidate.write_bytes(data)
                argv = ["deploy.py", entry["version"], str(candidate), *entry["tools"], "--check"]
                output = io.StringIO()
                with patch.object(sys, "argv", argv), contextlib.redirect_stdout(output):
                    with self.assertRaises(SystemExit):
                        D.main()
                return json.loads(output.getvalue())["errors"]

            old = {"version": "v1.66", "status": "watch", "ts": NOW - 10000, "check10_ok_at": NOW - 9000}
            deps.write_text(json.dumps([old]))
            with patch.multiple(D, HOME=directory, AG=str(shop), MD=str(meta)), \
                 patch.object(D.time, "time", return_value=NOW), \
                 patch.object(D, "guard", return_value=[]), \
                 patch.object(D, "stage_sources", return_value=({}, {})) as stage:
                self.assertIn("v1.68 waits until v1.66 is kept", verdict(raw))
                changed = json.loads(raw)
                changed["_toolsrc"]["restock"]["test"] += "# changed\n"
                self.assertIn("the queued draft does not match its recorded owner approval",
                              verdict(json.dumps(changed, ensure_ascii=False).encode()))
                stage.assert_not_called()
                old["status"] = "kept"
                deps.write_text(json.dumps([old]))
                self.assertEqual(verdict(raw), [])
                stage.assert_called_once()


class StrategyCap(unittest.TestCase):
    def test_direct_deploy_rejects_third_strategy_and_audits_the_result(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shop = root / "shop"
            shop.mkdir()
            meta = root / "meta"
            queue = meta / "agent"
            queue.mkdir(parents=True)
            (root / "run.sh").write_text("exec python /foo/market-kit/agent_kit.py run\n")
            (shop / "agent.json").write_text(json.dumps({"goal": "live goal"}))
            draft = queue / "draft.json"
            draft.write_text(json.dumps({"goal": "fixed goal"}))
            other = root / "other.json"
            other.write_text(json.dumps({"goal": "modified price"}))
            entry = {"version": "v1.100", "draft": draft.name, "tools": [], "error_fix": True,
                     "what": "correct missing totals"}
            (queue / "queue.json").write_text(json.dumps({"entries": [entry]}))
            deploys = [{"status": "kept", "version": "v1.98", "ts": NOW - 3 * 3600},
                       {"status": "rolled_back", "version": "v1.99", "ts": NOW - 3 * 3600}]
            day_start = D.limits.deployment_policy(None, [], NOW)["kst_day_start"]
            now = day_start + 12 * 3600
            for dep in deploys:
                dep["ts"] = day_start + 60
            (meta / "deploys.json").write_text(json.dumps(deploys))
            with patch.multiple(D, HOME=directory, AG=str(shop), MD=str(meta)), patch.object(
                D.time, "time", return_value=now
            ), patch.object(D, "guard", return_value=[]):
                def launch(candidate, check=False):
                    args = ["deploy.py", entry["version"], str(candidate)] + (["--check"] if check else [])
                    output = io.StringIO()
                    with patch.object(sys, "argv", args), contextlib.redirect_stdout(output):
                        with self.assertRaises(SystemExit) as result:
                            D.main()
                    return result.exception.code, json.loads(output.getvalue())

                rc, rejected = launch(other)
                self.assertEqual((rc, rejected["deployment_policy"]["kind"]), (1, "strategy"))
                self.assertIn("two strategy deployments", " ".join(rejected["errors"]))
                decisions = queue / "decisions.jsonl"
                audit = json.loads(decisions.read_text())
                self.assertFalse(audit["admitted"])
                self.assertEqual(audit["deployment_policy"], rejected["deployment_policy"])
                rc, allowed = launch(draft, check=True)
                self.assertEqual((rc, allowed["deployment_policy"]["kind"]), (0, "error_fix"))
                del entry["error_fix"]
                entry["structural_fix"] = True
                (queue / "queue.json").write_text(json.dumps({"entries": [entry]}))
                rc, allowed = launch(draft, check=True)
                self.assertEqual((rc, allowed["deployment_policy"]["kind"]), (0, "structural_fix"))
                self.assertEqual(json.loads(decisions.read_text()), audit)


class WatchRule(unittest.TestCase):
    def test_newest_watch_needs_its_check(self):
        deps = [
            {"version": "v1.55", "ts": NOW - 300, "status": "watch", "watch_rules": 2}
        ]
        self.assertEqual(len(D.watch_errs(deps, NOW)), 1)
        deps[0]["check10_ok_at"] = NOW - 10
        self.assertEqual(D.watch_errs(deps, NOW), [])

    def test_only_the_newest_watch_counts(self):
        deps = [
            {
                "version": "v1.55",
                "ts": NOW - 3000,
                "status": "watch",
                "check10_ok_at": NOW - 2400,
            },
            {"version": "v1.56", "ts": NOW - 300, "status": "watch", "watch_rules": 2},
        ]
        self.assertIn("v1.56", D.watch_errs(deps, NOW)[0])

    def test_no_hold_blocks_after_the_check(self):
        v156 = {
            "version": "v1.56",
            "ts": NOW - 7000,
            "status": "watch",
            "hold_until": NOW + 3600,
            "check10_ok_at": NOW - 6000,
        }
        self.assertEqual(D.watch_errs([v156], NOW), [])  # written before the rule: its hold no longer blocks
        new = {
            "version": "v1.55",
            "ts": NOW - 7000,
            "status": "watch",
            "hold_until": NOW + 3600,
            "watch_rules": 2,
            "eval_h": 4,
            "check10_ok_at": NOW - 6000,
        }
        self.assertEqual(D.watch_errs([new], NOW), [])

    def test_no_daily_cap(self):
        src = open(os.path.join(META, "deploy.py")).read()
        self.assertNotIn("already 4 deploys", src)
        self.assertIn(
            "supply window open or opening within 90 s", src
        )  # this guard stays


class DroppedBlock(unittest.TestCase):
    def test_hash_is_what_the_watchdog_read_from_the_goal(self):
        g2 = drop(G, "memo")
        self.assertIsNone(D.block(g2, "memo"))
        got = D.dropped_blocks(G, g2)
        self.assertEqual(sorted(got), ["memo"])
        want, basis = W.expected_code(G, {}, "memo")
        self.assertEqual((got["memo"]["logic"], basis), (want, "goal"))
        self.assertEqual(W.expected_code(g2, got, "memo"), (want, "pinned"))
        self.assertEqual(D.dropped_blocks(G, G), {})
        self.assertEqual(D.dropped_blocks(g2, G), {})  # a block put back is not a drop


class PinAfterDrop(unittest.TestCase):
    """The shop forges its own memo after the block left the goal: the watchdog puts the block's code back."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="drop-test-")
        self.saved = (W.AG, W.MD, W.get)
        W.AG, W.MD = self.tmp + "/agent", self.tmp + "/meta"
        W.get = lambda path: {"open": False, "opens_at": 9e12}
        g2 = drop(G, "memo")
        b = D.block(G, "memo")
        os.makedirs(W.AG + "/tools/memo")
        json.dump({"goal": g2}, open(W.AG + "/agent.json", "w"))
        open(W.AG + "/tools/memo/logic.py", "w").write(
            "def run(args, ctx):\n    return {'ok': True}  # the shop's own\n"
        )
        os.makedirs(W.MD + "/snap/v1.54/tools/memo")
        open(W.MD + "/snap/v1.54/tools/memo/logic.py", "w").write(b["logic"])
        os.makedirs(W.MD + "/pinned")
        json.dump(D.dropped_blocks(G, g2), open(W.MD + "/pinned/manifest.json", "w"))
        self.deps = [
            {"version": "v1.54", "ts": NOW - 90000, "status": "kept", "prev": "v1.53"},
            {
                "version": "v1.55",
                "ts": NOW - 80000,
                "status": "kept",
                "prev": "v1.54",
                "blocks_dropped": ["memo"],
            },
        ]

    def tearDown(self):
        W.AG, W.MD, W.get = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_would_restore_from_the_snapshot(self):
        r = W.pin_check(self.deps, {}, dry=True)
        row = next(x for x in r["tools"] if x[0] == "memo")
        self.assertEqual(row[1:], ["differs", "pinned", "snapshot copy: same"])
        self.assertEqual(r["would_restore"], {"memo": "differs"})

    def test_without_the_manifest_it_would_not_know(self):
        os.remove(W.MD + "/pinned/manifest.json")  # throwaway folder of this test
        r = W.pin_check(self.deps, {}, dry=True)
        row = next(x for x in r["tools"] if x[0] == "memo")
        self.assertEqual(
            row[1:3], ["ok", "no code on record"]
        )  # the shop's own code would stay


if __name__ == "__main__":
    unittest.main(verbosity=2)
