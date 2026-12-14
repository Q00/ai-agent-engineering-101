"""The running kit keeps the goal it read at startup, while the shim reloads patches."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import llm_shim


class GoalSyncTest(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parent.parent
        self.startup = json.loads((root / "agent.json").read_text(encoding="utf-8"))["goal"]
        self.patches = json.loads((root / "ops/goal_patches.json").read_text(encoding="utf-8"))
        # The migration is deterministic. An active payment incident on the deployed shop is
        # a distinct input covered by the E-16 tests, and must never be cleared for this test.
        fixture = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (fixture / "ops").mkdir()
        (fixture / "agent.json").write_text(json.dumps({"goal": self.startup}))
        (fixture / "ops/goal_patches.json").write_text(json.dumps(self.patches))
        self.enterContext(patch.object(llm_shim, "ROOT", fixture))

    def test_running_kit_and_restarted_kit_receive_the_same_goal_twice(self):
        # The migration input doubles as the December 11 fixture. Undo the five
        # historical patches to recreate and fingerprint the actual boot input.
        previous = next((p["old"] for p in self.patches if p["old"].startswith("STRATEGY 12-11")), None)
        self.assertIsNotNone(previous, "the already running kit needs a migration from 12-11")
        loaded = previous
        for index in (10, 8, 7, 6, 2):
            rule = self.patches[index]
            loaded = loaded.replace(rule["new"], rule["old"])
        self.assertEqual(hashlib.sha256(loaded.encode()).hexdigest(),
                         "31be3b196c650ce3ff0721bbd51c1fd7178cfb6aba8375cf49ed7010e5854a8e")
        # A restart between the December 12 migration and its review may also
        # have loaded the intermediate goal. Recover that exact input.
        intermediate = self.startup
        for rule in reversed(self.patches[21:]):
            intermediate = intermediate.replace(rule["new"], rule["old"])
        self.assertEqual(hashlib.sha256(intermediate.encode()).hexdigest(),
                         "1ca864f5276d859c6ede89ce75c05bc7005f12a6b482de5743269502c6fd4046")
        before = "Market: fixture\n\nYour goal: "
        after = "\n\nYour personality: fixture\n\nYour notes:\nRULES"
        customer = {"role": "user", "content": "Messages waiting for you (answer with reply):\n생수 2L 6병"}
        for version, goal in (("loaded", loaded), ("expanded", previous),
                              ("intermediate", intermediate), ("restart", self.startup)):
            with self.subTest(version=version):
                request = {"messages": [{"role": "user", "content": before + goal + after}, dict(customer)]}
                for _ in range(2):
                    request = llm_shim.goal_patch(request)
                    self.assertEqual(request["messages"][0]["content"], before + self.startup + after)
                    self.assertEqual(request["messages"][1], customer)
                controls = request["messages"][0]["content"].split("CHANGE CONTROL. ")[1].split("\n")[0]
                self.assertIn("failed [S..] scenario for that tool or the current [>] task naming it", controls)
                self.assertIn("2 attempts per tool per 6 h including failures", controls)
                self.assertIn("S1 scenario for that tool exempts it only from the 6 h limit", controls)
                self.assertIn("3 forges per tool per run, even under S1", controls)
                self.assertIn("Redesign a tool forged 5+ times in 24 h", controls)

    def test_opening_and_reissue_rules_reach_the_model_before_old_instructions(self):
        request = {"messages": [{"role": "user", "content": self.startup}]}
        delivered = llm_shim.goal_patch(request)["messages"][0]["content"]
        for field in ("supply.open=false", "/api/restock", "closes_at_ts", "429"):
            with self.subTest(field=field):
                self.assertIn(field, delivered[:1200])
        for obsolete in ("5분간 따로", "top-3 stocked", "0.5 book", "100% at cost",
                         "until <=2h", "155 s ahead", "offer the two closest"):
            with self.subTest(obsolete=obsolete):
                self.assertFalse(obsolete in delivered, obsolete)
