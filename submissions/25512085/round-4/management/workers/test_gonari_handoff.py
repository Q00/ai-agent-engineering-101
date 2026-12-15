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
        return audit.publish(self.base, self.lint, int(time.time()), self.receipts)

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

    def test_receipt_submission_failure_new_version_and_old_result(self):
        def submit(d):
            relay.record(self.rows, json.dumps(dict(action="forge_tool", args=d)))
            req = gate.tool_versions.submit_request(self.inbox, d)
            self.assertEqual(self.publish()["results"][0]["status"], "proposed")
            reply = json.dumps(dict(queued=True, request_id=req))
            with (self.root/"logs/react.jsonl").open("a") as f:
                print(json.dumps(dict(action="forge_tool", ts=int(time.time()), observation=reply)), file=f)
            self.assertEqual(self.publish()["results"][0]["status"], "queued")
            result, = gate.worker.scan_once()
            self.assertEqual(result["request_id"], req)
            return result
        relay.record(self.rows, '{"action":"sleep"}')
        self.assertTrue(self.publish()["items"][0]["delivered"])
        self.assertFalse(self.publish()["results"])
        submit(gate.draft(diagnosis_id=self.id,logic="open('bad','w')"))
        first = self.publish()["results"][0]
        self.assertEqual((first["id"], first["status"], first["test"]), (self.id, "failed", "not_run"))
        result = submit(gate.draft(diagnosis_id=self.id))
        state = self.publish()
        self.assertEqual(state["results"][0]["status"], "published")
        self.registry(self.name, 2, "0"*64)
        self.assertEqual(self.publish()["results"][0]["status"], "published")
        self.registry(self.name, 2, result["bundle_sha"])
        state = self.publish()
        self.assertEqual(state["results"][0]["status"], "active")
        self.assertNotEqual(self.id, state["items"][0]["id"])
        self.assertIsNone(state["items"][0]["delivered"])
        self.lint["diagnostics"]["groups"].clear()
        self.assertEqual(self.publish()["results"][0]["id"], self.id)
        self.assertNotIn("logic.py source", json.dumps(state))

    def test_unrelated_published_request_does_not_match(self):
        d = gate.draft(diagnosis_id=self.id)
        relay.record(self.rows,json.dumps(dict(action="forge_tool", args=d)))
        gate.tool_versions.submit_request(self.inbox, {**d,"description":"different"})
        gate.worker.scan_once()
        self.assertEqual(self.publish()["results"][0]["status"], "proposed")
        self.log.write_text(json.dumps(dict(request_id=relay.request_id(d), status="published",
                                           tool=self.name, ts=NOW-60))+"\n")
        self.assertEqual(self.publish()["results"][0]["status"], "proposed")

    def test_duplicate_receipts_cannot_certify_publication(self):
        d = gate.draft(diagnosis_id=self.id)
        relay.record(self.rows, json.dumps(dict(action="forge_tool", args=d)))
        stamp = json.loads(self.receipts.read_text())["ts"]
        row = dict(request_id=relay.request_id(d),tool=self.name,ts=stamp,status="published",
                   lint="healthy",test="passed",version=2,bundle_sha="a"*64)
        self.log.write_text((json.dumps(row)+"\n")*2)
        self.registry(self.name, 2, row["bundle_sha"])
        self.assertEqual(self.publish()["results"][0]["status"], "unconfirmed")

    def test_followup_and_receipt_only_after_parseable_action(self):
        m = idle()
        note, first = relay.offer(None, m, "demo")
        relay.record(first, "model disconnected")
        self.assertFalse(self.receipts.exists())
        self.assertTrue(note)
        m += [dict(role="assistant", content='{"action":"read_tool"}'),
              dict(role="user",content="Observation: fixture")]
        self.assertEqual(relay.offer(None, m, "demo")[1], first)
        relay.record(first, '{"action":"sleep"}')
        other = idle()
        other[1]["content"] += " new run"
        self.assertFalse(relay.offer(None, other, "demo")[1])
        self.assertNotIn("new run", self.receipts.read_text())

    def test_invalid_report_does_not_reach_prompt(self):
        for data in [b'{}',b'not JSON', b'{"items": [{}]}']:
            self.feed.write_bytes(data)
            self.assertEqual(relay.offer(None,idle(),"demo"), ("", []))

    def test_return_to_ordinary_context_after_customer(self):
        with patch.object(audit, "PROTECTED", {self.name}):
            self.publish()
        current = idle()
        current[0]["content"] += " A2A customers are waiting."
        self.assertEqual(relay.offer(None, current, "demo"), ("", []))
        ordinary = idle() + [idle()[1]]
        note, rows = relay.offer(None, ordinary, "demo")
        self.assertIn(self.id, note)
        self.assertTrue(rows[0]["review"])
        ordinary += [dict(role="assistant", content='{"action":"read_tool"}'),
                     dict(role="user",content="Observation: fixture")]
        self.assertEqual(relay.offer(None, ordinary, "demo"), ("", []))
