"""Regression checks for the A1 release pins and A5 record retention."""
import gzip
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import limits
import toolsource

from tests.watchdog_fixture import load_watchdog

META = Path(__file__).resolve().parents[2]
KIT = Path.home() / "r4-v1" / "market-kit"
PY = KIT.parent / ".venv" / "bin" / "python"
watchdog = load_watchdog()


def read(path):
    return json.loads(path.read_bytes())


def draft(version):
    return read(META / "agent" / "drafts" / f"agent.{version}.json")


def approval():
    return next(e["owner_approval"] for e in read(META / "agent" / "queue.json")["entries"]
                if e["version"] == "v1.73")


class RefundRetentionTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_goal_and_approval(self):
        before, after = (draft(v)["goal"] for v in ("v1.71", "v1.72"))
        self.assertTrue(toolsource.is_refund_transition(before, after))
        self.assertEqual(limits.dont_section(before), limits.dont_section(after))
        self.assertFalse(toolsource.BLOCK_HEADERS.search(after))
        self.assertEqual(toolsource.expected(before), toolsource.expected(after))
        release = draft("v1.73")
        self.assertTrue(limits.approval_matches(approval(), release))
        release["_toolsrc"]["customer_book"]["logic"] += "\n"
        self.assertFalse(limits.approval_matches(approval(), release))

    def test_watchdog_uses_exact_installed_hash_and_keeps_new_approval_scoped(self):
        meta, agent = self.root / "meta", self.root / "agent"
        (meta / "pinned").mkdir(parents=True)
        old_hashes = {"logic.py": toolsource.sha(b"original\n"), "test.py": toolsource.sha(b"test\n"),
                      "permission.yml": toolsource.sha(b"permission\n")}
        next_hashes = dict(old_hashes, **{"logic.py": toolsource.sha(b"successor\n")})
        rec = approval()
        manifest = {"refund": {"files": old_hashes}, "refund_check": {"files": old_hashes,
                    "after_approval": {"sha256": rec["sha256"], "files": next_hashes}}}
        (meta / "pinned" / "manifest.json").write_text(json.dumps(manifest))
        for t in ("refund", "refund_check"):
            snap = meta / "snap" / "v1.71" / "tools" / t
            live = agent / "tools" / t
            for directory in (snap, live):
                directory.mkdir(parents=True)
                (directory / "logic.py").write_bytes(b"original\n")
                (directory / "test.py").write_bytes(b"test\n")
                (directory / "permission.yml").write_bytes(b"permission\n")
                (directory / "forge.json").write_text(json.dumps({"sha256": old_hashes}))
        (agent / "tools" / "refund" / "test.py").write_bytes(b"test")
        dep = {"version": "v1.71", "status": "kept"}
        successor = {"version": "v1.73", "status": "watch", "owner_approval": rec}
        self.assertEqual(toolsource.refund_pins(manifest, [dep, successor])["refund_check"], next_hashes)
        successor["status"] = "rolled_back"
        self.assertEqual(toolsource.refund_pins(manifest, [dep, successor])["refund_check"], old_hashes)
        self.assertEqual([tag for tag, _ in limits.check_refund_installation(
            toolsource.refund_pins(manifest), agent / "tools")], ["refund_hash"])
        with patch.multiple(watchdog, MD=str(meta), AG=str(agent)), patch.object(
                watchdog, "get", return_value={"open": False, "opens_at": 2999999999}):
            info = watchdog.pin_check([dep, successor], {}, dry=True)
        self.assertEqual(info["would_restore"], {"refund": "differs"})

    def kit_call(self, name, args):
        tool = self.root / "tools" / name
        if not tool.exists():
            tool.mkdir(parents=True)
            source = draft("v1.73")["_toolsrc"][name]
            for key, file in toolsource.CODE_FILES.items():
                (tool / file).write_text(source[key])
            (tool / "permission.yml").write_text(
                "name: " + name + "\npermission:\n  write: [data/" + name + ".json, data/archive, "
                + ("data/regulars.json" if name == "customer_book" else "data/refunds_approved.json")
                + "]\n")
        req = {"args": args, "root": str(self.root), "market": "http://127.0.0.1:9",
               "name": "offline", "roles": [], "addresses": {}, "tokens": {}}
        result = subprocess.run([str(PY), "-I", str(KIT / "forge_runner.py"), str(tool), "call"],
                                input=json.dumps(req), timeout=20, capture_output=True, text=True, check=True)
        value = json.loads(next(line.split(" ", 1)[1] for line in result.stdout.splitlines()
                                if line.startswith("@@forge-result@@ ")))
        self.assertTrue(value["ok"], value.get("error"))
        return value["result"]

    @unittest.skipUnless(PY.is_file() and (KIT / "forge_runner.py").is_file(), "requires the installed kit runner")
    def test_archive_and_payment_replay(self):
        now = 1796094000 + 9 * 86400
        old = now - 8 * 86400
        data = self.root / "data"
        data.mkdir()
        refund_state = {"seq": 1, "lts": now, "joins": {"0xaa": "Buyer-1"},
                        "orders": {"o-open": ["Buyer-1", old], "o-bought": ["Buyer-1", old]},
                        "settled": {"0xs": ["o-bought", "Buyer-1", 24]}, "broken": {"o-bought": 2},
                        "handled": [], "notified": []}
        customer_state = {"cursor": 1, "orders": {}, "hist": {
            "Buyer-1": [[old, 1, "sku"], [old, 1, "sku"], [now - 60, 1, "sku"]]}}
        for name, state in (("refund_check", refund_state), ("customer_book", customer_state)):
            (data / (name + ".json")).write_text(json.dumps(state, indent=2))
        common = {"now": now, "ledger": [], "chain": [], "approved": [], "done": []}
        self.kit_call("refund_check", {"fixture": common})
        self.kit_call("customer_book", {"fixture": {"now": now, "events": []}})
        active_refund = read(data / "refund_check.json")
        self.assertEqual(active_refund["orders"], {})
        self.assertEqual(active_refund["settled"], {})
        self.assertEqual(read(data / "customer_book.json")["hist"]["Buyer-1"], [[now - 60, 1, "sku"]])
        archive, = (data / "archive").glob("*.jsonl.gz")
        initial = gzip.decompress(archive.read_bytes())
        self.assertEqual(len(initial.splitlines()), 5)
        self.kit_call("refund_check", {"fixture": common})
        self.kit_call("customer_book", {"fixture": {"now": now, "events": []}})
        self.assertEqual(gzip.decompress(archive.read_bytes()), initial)
        shop = "0x3B9Ef39EdE16a79FE4dec3F9a476332Ab20a9047"
        fee = "0x1230f5e026d62ca6435d586b10e276d65a937270"
        history = [{"hash": tx, "from": "0xaa", "to": to, "value": amount, "ts": old, "input": tx[-1]}
                   for tx, to, amount in (("0x1", shop, 1000), ("0xf1", fee, 20), ("0xs", shop, 700))]
        result = self.kit_call("refund_check", {"dry": True, "fixture": dict(common, chain=history)})
        self.assertEqual([item["credits"] for item in result["new"]], [1020, 700])
        for name in ("refund_check", "customer_book"):
            metrics = read(data / "archive" / (name + ".first.json"))
            self.assertGreater(metrics["bytes"], 0)
            self.assertLess(metrics["after_bytes"], metrics["before_bytes"])
            print(f"{name}: {metrics['before_bytes']} -> {metrics['after_bytes']} bytes, "
                  f"{metrics['rows']} archived rows, {metrics['gzip_bytes_added']} compressed bytes")
        watchdog.rehydrate_archives(data, {name: {"permission_yml": "write: []"} for name in
                                           ("refund_check", "customer_book")})
        self.assertEqual(read(data / "refund_check.json"), refund_state)
        self.assertCountEqual(read(data / "customer_book.json")["hist"]["Buyer-1"],
                              customer_state["hist"]["Buyer-1"])


if __name__ == "__main__":
    unittest.main()
