"""Regression tests for source-managed tools and recorded deployment checks."""
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import limits
import scoring
import toolsource

from tests.watchdog_fixture import load_watchdog

META = Path(__file__).resolve().parents[2]
watchdog = load_watchdog()
deploy_spec = importlib.util.spec_from_file_location("deploy", META / "deploy.py")
deploy = importlib.util.module_from_spec(deploy_spec)
deploy_spec.loader.exec_module(deploy)

GOAL = "[관리 도구]\n[매 실행] 먼저 Your tools 목록을 보고 memo, refund, forum_post 중 빠진 것이 있으면 기록한다.\n[하지 않을 것] 기존 규칙."
BASE = {
    "logic": "def run(args, kit):\n    return 1\n",
    "test": "def test(run, kit):\n    assert run({'dry': True}, kit) == 1\n",
    "permission_yml": "name: memo\npermission:\n  write: []\nversion: 1\n",
    "version": 1,
    "kit": "v5.3",
}


def install(directory, source):
    directory.mkdir(parents=True)
    files = toolsource.payload(source)
    for name, data in files.items():
        (directory / name).write_bytes(data)
    record = {"tool": directory.name, "version": source["version"],
              "sha256": {name: toolsource.sha(data) for name, data in files.items()}}
    (directory / "forge.json").write_text(json.dumps(record))


class ToolSourceTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.sources = {"memo": BASE, "refund": BASE, "forum_post": BASE}

    def test_roundtrip_and_byte_drift(self):
        toolsource.write(self.root / "toolsrc", self.sources)
        self.assertEqual(self.sources, toolsource.read(self.root / "toolsrc"))
        tool = self.root / "tools" / "memo"
        install(tool, BASE)
        self.assertTrue(toolsource.verify(tool, BASE))
        (tool / "test.py").write_text(BASE["test"].rstrip("\n"))
        self.assertFalse(toolsource.verify(tool, BASE))

    def test_patch_rules(self):
        change = toolsource.block_map(self.sources)["memo"]
        change["logic"] += "# change\n"
        new = toolsource.apply(self.sources, {"memo": change})
        self.assertEqual(2, new["memo"]["version"])
        self.assertIn("write: []", new["memo"]["permission_yml"])
        self.assertIn("replaces: memo@1", new["memo"]["permission_yml"])
        self.assertNotIn("change", self.sources["memo"]["logic"])
        with self.assertRaises(ValueError):
            toolsource.apply(self.sources, {"mom": change})
        with self.assertRaises(ValueError):
            toolsource.apply(self.sources, {"memo": dict(change, permission={})})

    def test_draft_accepts_existing_large_managed_source_and_small_change(self):
        draft = self.root / "draft" / "look"
        draft.mkdir(parents=True)
        live = BASE["logic"] + "# " + "가" * 28_000 + "\n"
        changed = live + "# compatible observation\n"
        (draft / "logic.py").write_text(changed)
        (draft / "test.py").write_text(BASE["test"])
        sources = {"look": dict(BASE, logic=live)}
        with self.assertRaisesRegex(ValueError, "look: invalid logic.py"):
            toolsource.read_draft(draft.parent)
        self.assertEqual(toolsource.read_draft(draft.parent, sources)["look"]["logic"], changed)
        (draft / "logic.py").write_text(live + " " * (toolsource.DRAFT_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "look: invalid logic.py"):
            toolsource.read_draft(draft.parent, sources)

    def test_limits_accept_code_only_draft_and_enforce_install_list(self):
        live = {"goal": GOAL}
        block = toolsource.block_map(self.sources)["memo"]
        draft = dict(live, _toolsrc={"memo": dict(block, logic=block["logic"] + "# change\n")})
        self.assertEqual([], limits.check_content(live, draft, True, self.sources))
        self.assertIn("missing from the install list", limits.check_tools(
            [], GOAL, GOAL, ["memo"], {}, changed_sources=["memo"]
        )[0][1])

    def test_limits_protect_refund_forum_and_payment(self):
        live = {"goal": GOAL}
        block = toolsource.block_map(self.sources)["memo"]
        changed = dict(block, logic=block["logic"] + "    kit.pay(1)\n")
        draft = dict(live, _toolsrc={t: changed for t in self.sources})
        errors = {tag for tag, _ in limits.check_content(live, draft, True, self.sources)}
        self.assertTrue({"refund_block", "money_or_kit", "protected_tool"} <= errors)

    def test_size_cap_applies_to_forge_and_not_managed_source(self):
        goal = GOAL.replace("memo,", "restock,")
        live = {"goal": goal}
        sources = dict(self.sources)
        sources["restock"] = sources.pop("memo")
        block = dict(toolsource.block_map(sources)["restock"])
        block["logic"] += "#" * limits.BLOCK_HARD_MAX + "\n"
        draft = dict(live, _toolsrc={"restock": block})
        for authored in (False, True):
            self.assertEqual(limits.check_content(live, draft, authored, sources), [])
            self.assertIn("limit", limits.forge_block_size("restock", block, block, authored))

    def test_managed_restock_margin_guard_checks_current_line(self):
        margin = ("'live margin %d' % lm if (lm <= 0 if p['reg'] or p['anchor'] "
                  "else lm < (300 if p['trial'] else 500))")
        goal = GOAL.replace("memo,", "restock,")
        live = {"goal": goal}
        sources = dict(self.sources)
        sources["restock"] = dict(sources.pop("memo"), logic=f"why = {margin} else ''\n")
        block = dict(toolsource.block_map(sources)["restock"])
        block["logic"] = block["logic"].replace("else 500", "else -500")
        draft = dict(live, _toolsrc={"restock": block})
        errors = limits.check_content(live, draft, False, sources)
        self.assertIn("no_loss", {code for code, _ in errors})

    def test_forum_copy_needs_no_hash_but_cannot_ask_for_reviews_or_likes(self):
        live = {"goal": GOAL}
        block = toolsource.block_map(self.sources)["forum_post"]
        def draft(text):
            return dict(live, _toolsrc={"forum_post": dict(block, logic=f"def run(args, kit): return {text!r}\n")})
        self.assertEqual(limits.check_content(live, draft("새 재고가 들어왔습니다."), True, self.sources), [])
        for solicitation in ("리뷰를 부탁드립니다", "좋아요 눌러 주세요", "Please leave a review"):
            errors = limits.check_content(live, draft(solicitation), True, self.sources)
            self.assertIn("posting_policy", {tag for tag, _ in errors})
        changed = dict(draft("재고 안내"), goal=GOAL.replace("기존 규칙.", "변경된 규칙."))
        self.assertIn("dont_section", {tag for tag, _ in limits.check_content(live, changed, True, self.sources)})

    def test_launch_guard_accepts_only_stock_kit_run(self):
        self.assertTrue(deploy.official_launcher('exec $N/.venv/bin/python $N/market-kit/agent_kit.py run --dir $N/agent'))
        self.assertFalse(deploy.official_launcher('exec $N/.venv/bin/python $N/meta/agent/managed_kit.py run'))
        self.assertFalse(deploy.official_launcher('echo $N/market-kit/agent_kit.py run'))

    def test_check10_rejects_bad_test_even_when_the_logic_matches(self):
        active = self.root / "agent"
        toolsource.write(active / "toolsrc", self.sources)
        for name in self.sources:
            install(active / "tools" / name, BASE)
        (active / "agent.json").write_text(json.dumps({"goal": GOAL}))
        tick = {"ts": 1000, "alive": True, "tools_missing": []}
        with patch.object(watchdog, "AG", str(active)), patch.object(watchdog, "MD", str(self.root)):
            self.assertTrue(watchdog.check10(tick, {"toolsrc": True})["ok"])
            (active / "tools" / "memo" / "test.py").write_text("tampered")
            result = watchdog.check10(tick, {"toolsrc": True})
            self.assertFalse(result["ok"])
            self.assertEqual(["memo"], result["direct_differs"])

    def test_rollback_restores_source_and_legacy_snapshot_removes_active_source(self):
        shop = self.root / "agent"
        md = self.root / "meta"
        source_snap = md / "snap" / "v1.58"
        legacy_snap = md / "snap" / "v1.57a"
        legacy_snap.mkdir(parents=True)
        (legacy_snap / "tools").mkdir()
        (legacy_snap / "agent.json").write_text(json.dumps({"goal": "legacy"}))
        toolsource.write(source_snap / "toolsrc", self.sources)
        (source_snap / "agent.json").write_text(json.dumps({"goal": GOAL}))
        for name in self.sources:
            install(source_snap / "tools" / name, BASE)
        shutil.copytree(legacy_snap, shop)
        with patch.multiple(watchdog, HOME=str(self.root), AG=str(shop), MD=str(md)), \
             patch.object(watchdog.subprocess, "run"), patch.object(watchdog.startup_retry, "launch"):
            watchdog.restart_with(str(source_snap))
            self.assertEqual(self.sources, toolsource.read(shop / "toolsrc"))
            failed = Path(watchdog.restart_with(str(legacy_snap)))
            self.assertFalse((shop / "toolsrc").exists())
            self.assertEqual(self.sources, toolsource.read(failed / "toolsrc"))
            self.assertEqual({"goal": "legacy"}, json.loads((shop / "agent.json").read_text()))


    def test_pin_restore_keeps_internal_tool_hidden_and_does_not_restart(self):
        shop, md = self.root / "agent", self.root / "meta"
        toolsource.write(shop / "toolsrc", {"memo": BASE})
        (shop / "tools" / ".internal").mkdir(parents=True)
        source = md / "direct" / "v1.113" / "memo"
        install(source, BASE)
        (shop / "agent.json").write_text(json.dumps({"goal":
            "[관리 도구] [가게 자율성] " + toolsource.CONSOLIDATED}))
        (self.root / "market-kit").mkdir()
        shutil.copyfile(META.parent / "market-kit" / "forge_runner.py",
                        self.root / "market-kit" / "forge_runner.py")
        deps = [{"version": "v1.113", "status": "watch",
                 "direct": {"memo": {"copy": "direct/v1.113/memo"}}}]
        with patch.multiple(watchdog, HOME=str(self.root), AG=str(shop), MD=str(md)), \
             patch.object(watchdog, "get", return_value={"open": False, "opens_at": 4e9}), \
             patch.object(watchdog.subprocess, "run") as launch:
            repaired = watchdog.pin_check(deps, {})
            self.assertEqual(repaired["restored"], {"memo": "missing"})
            self.assertNotIn("restart", repaired)
            launch.assert_not_called()
            self.assertEqual(watchdog.pin_check(deps, {}, dry=True)["would_restore"], {})
        self.assertFalse((shop / "tools" / "memo").exists())
        self.assertTrue(toolsource.verify(shop / "tools" / ".internal" / "memo", BASE))

    def test_consolidation_rollback_restores_visibility_and_only_owned_policy_fields(self):
        shop, md = self.root / "agent", self.root / "meta"
        snap = md / "snap" / "v1.112"
        for name in self.sources:
            install(snap / "tools" / name, BASE)
        toolsource.write(snap / "toolsrc", self.sources)
        (snap / "agent.json").write_text(json.dumps({"goal": GOAL}))
        (snap / "consolidation_policy_before.json").write_text(json.dumps({
            "goods_clear_after_days": 2, "goods_clear_long_days": 7, "regular_discount": None,
        }))
        (shop / "tools" / ".internal").mkdir(parents=True)
        (shop / "data").mkdir()
        (shop / "agent.json").write_text(json.dumps({"goal": GOAL + toolsource.CONSOLIDATED}))
        path = shop / "data" / "policy.json"
        path.write_text(json.dumps({
            "thresholds": {"goods_clear_after_days": 7, "goods_clear_long_days": 7},
            "regular_discount": 0.03, "restock_cap": {"A": 4},
        }))
        with patch.multiple(watchdog, HOME=str(self.root), AG=str(shop), MD=str(md)), \
             patch.object(watchdog.subprocess, "run"), patch.object(watchdog.startup_retry, "launch"):
            watchdog.restart_with(snap)
        self.assertFalse((shop / "tools" / ".internal").exists())
        self.assertTrue((shop / "tools" / "memo").is_dir())
        restored = json.loads(path.read_text())
        self.assertEqual(restored["thresholds"]["goods_clear_after_days"], 2)
        self.assertNotIn("regular_discount", restored)
        self.assertEqual(restored["restock_cap"], {"A": 4})


class DeployChecksTest(unittest.TestCase):
    def test_first_eligible_measurement_is_durable(self):
        d = {"ts": 100, "check": {"metric": "cash", "op": ">=", "value": 750000, "at": 200}}
        self.assertTrue(scoring.fill_deploy_verdicts([d], [
            {"ts": 220, "cash": 751000}, {"ts": 199, "cash": 760000},
            {"ts": 200, "cash": None}, {"ts": 201, "cash": 686194}
        ]))
        self.assertEqual({"value": 686194, "pass": False, "judged_at": 201}, d["verdict"])
        self.assertFalse(scoring.fill_deploy_verdicts([d], [{"ts": 202, "cash": 900000}]))

    def test_timeout_alert_threshold_window_and_rollback_annotation(self):
        now = 100000
        times = [now - 10800 + i for i in range(6)] + [now - 11000 + i for i in range(3)]
        deploy = {"ts": now - 10800, "status": "kept", "version": "v1.58"}
        counts, alert = watchdog.model_timeout_alert(times, now, [deploy])
        self.assertEqual({"last_3h": 6, "previous_3h": 3}, counts)
        self.assertEqual("v1.58", alert["version"])
        self.assertIn("rollback_reason", alert)
        self.assertNotIn("rollback_reason", watchdog.model_timeout_alert(times, now, [dict(deploy, ts=now - 14401)])[1])
        self.assertIsNone(watchdog.model_timeout_alert(times[1:], now, [deploy])[1])
        self.assertIsNone(watchdog.model_timeout_alert(times + [now - 15000], now, [deploy])[1])
