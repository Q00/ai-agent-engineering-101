"""Manager advice and publication without a model, wallets or real tools."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import test_publication_gate as gate
import gonari_findings as audit
import gonari_relay as relay

NOW = int(time.time())


def idle():
    return [{"role":"system", "content":"You are an autonomous agent in a live market."},
            {"role":"user", "content":relay.PREFIX+'{"shop":{"wallet":"demo"}}. Your Agent Card: demo\n\nYour Agent Card is local'}]


class Delivery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "project"
        for d in ("project/logs", "project/tools", "tool-forge/gonari-signals", "tool-forge/inbox"):
            (self.base / d).mkdir(parents=True, exist_ok=True)
        def registry(name, version, bundle):
            active = {name: {"version":version, "bundle_sha":bundle, "activated_at":NOW}}
            (self.root/"logs/tool_registry.json").write_text(json.dumps(dict(active=active, checked_at=NOW)))
        self.registry = registry
        self.feed = self.base / "tool-forge/gonari-signals/current.json"
        self.receipts = self.base / "events.jsonl"
        self.inbox = self.base / "tool-forge/inbox"
        self.log = self.base / "tool-forge/readonly_forge_log.jsonl"
        for p in [patch.multiple(relay, FEED=self.feed, EVENTS=self.receipts, RUNS={}, SEEN={}),
                  patch.object(relay, "shop_peer", return_value=True),
                  patch.multiple(gate.worker, KIT_DIR=gate.KIT, PROJECT=self.root, INBOX_DIR=self.inbox,
                                 PUBLISHED_DIR=self.base/"published", FAILED_DIR=self.base/"failed",
                                 LOG_FILE=self.log, STATE_FILE=self.base/"state")]:
            p.start()
            self.addCleanup(p.stop)
        self.name = "stock_probe"
        gate.direct.publish(self.root, gate.draft(), "fixture")
        snap = gate.tool_versions.read_version(self.root/"tools", self.name)
        self.registry(self.name, snap.version, snap.bundle_sha)
        (self.root/"logs/mind-liveness.json").write_text('{"pid":1}')
        self.finding = {"id":"abc", "tool":self.name, "kind":"repeated", "severity":"high",
                        "file":"logic.py", "line":11, "count":5, "reason":"PRIVATE TEXT", "path":"private"}
        self.lint = dict(diagnostics=dict(groups=[dict(id="grp",members=["abc"])],findings=[self.finding]),
                         reports=[])
        self.rows = self.publish()["items"]
        self.id = self.rows[0]["id"]

    def publish(self):
        return audit.publish(self.base, self.lint, int(time.time()))

    def test_confirmed_idle_only_and_stable_revision(self):
        self.finding["count"] += 1
        self.assertEqual(self.id, self.publish()["items"][0]["id"])
        note, rows = relay.offer(None, idle(), "demo")
        for item in ["6회", "11행", self.name, self.id, "회귀 검사"]:
            self.assertIn(item, note)
        self.assertNotIn("PRIVATE", note)
        self.assertNotIn("private", note)
        self.assertEqual(relay.offer(None, idle(), "other"), ("", []))
        for ix, marker in [(0,"A2A customers are waiting"), (1,"Messages waiting for you"),
                           (1,"Submit the approved tool package")]:
            m = idle()
            m[ix]["content"] += marker
            self.assertEqual(relay.offer(None, m, "demo"), ("", []))
        with patch.object(relay, "shop_peer", return_value=False):
            self.assertEqual(relay.offer(None, idle(), "demo"), ("", []))
        stale = json.loads(self.feed.read_bytes())
        stale["ts"] -= 181
        self.feed.write_text(json.dumps(stale))
        self.assertEqual(relay.offer(None, idle(), "demo"), ("", []))
        self.assertFalse(self.receipts.exists())

    def test_explicit_matching_action_only(self):
        d = gate.draft(diagnosis_id=self.id, fixture_id="probe")
        for args in [gate.draft(), {**d,"name":"wrong_tool"}, {**d,"diagnosis_id":"other"},
                     {**d,"approved_request":"ignored"}]:
            relay.record(self.rows, json.dumps(dict(action="forge_tool", args=args)))
        relay.record([{**self.rows[0], "review":True}], json.dumps(dict(action="forge_tool", args=d)))
        self.assertNotIn("request_id", self.receipts.read_text())
        relay.record(self.rows, json.dumps(dict(action="forge_tool", args=d)))
        event = json.loads(self.receipts.read_text().splitlines()[-1])
        self.assertEqual(event["request_id"], gate.tool_versions.submit_request(self.inbox, d))
        self.assertNotIn("fixture", self.receipts.read_text())

    def test_protected_and_unverified(self):
        self.finding["unverified"] = True
        self.assertFalse(self.publish()["items"])
        self.finding.pop("unverified")
        with patch.object(audit, "PROTECTED", {self.name}):
            row = self.publish()["items"][0]
            self.assertTrue(row["review"])
            self.assertIn("승인 전용", relay.offer(None, idle(), "demo")[0])
        self.registry(self.name, 3, "1"*64)
        self.assertFalse(self.publish()["items"])
