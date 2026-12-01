from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from direct_forge_policy import DirectForgeDenied, checked_qa, routing


class DirectForgePolicyTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_regular_approval_and_rules_routes(self):
        self.assertEqual(routing(self.root, "stock_view", {}), "direct")
        self.assertEqual(routing(self.root, "sales_rules_update", {"write": [r"rules\labels.json"]}), "rules_qa")
        for name, permission, previous in [
            ("sales_handler", {}, None),
            ("supply_batch", {}, None),
            ("refund_helper", {"wallet": ["pay"]}, None),
            ("signed_helper", {"wallet": ["sign"]}, None),
            ("pay_helper", {"pay": False}, None),
            ("checkout_view", {}, {"handles": [" A2A "]}),
            ("renamed_refund", {}, {"wallet": ["pay"]}),
        ]:
            with self.subTest(name=name):
                self.assertEqual(routing(self.root, name, permission, previous), "approval")

    def test_protected_path_variants(self):
        for path in ["QA/regress.py", "Qa", r"rules\..\qa", "qa. /regress.py", "//host/share",
                     "C:qa", "labels.json:qa", "rules/*.json", "QA~1/hidden", "logs/forge.jsonl",
                     "policy.json", "NoTeS.MD", "protected.key", "rules/NUL"]:
            with self.subTest(path=path), self.assertRaises(DirectForgeDenied):
                routing(self.root, "stock_view", {"write": [path]})

    def test_direct_network_requires_exact_market_host(self):
        self.assertEqual(routing(self.root, "stock_view", {"network": ["Market.OuroLabs.ai"]}), "direct")
        for host in ("external.invalid", "evil.market.ourolabs.ai", "market.ourolabs.ai.",
                     "market.ourolabs.ai:443", "https://market.ourolabs.ai",
                     "rpc-testnet.maroo.io", "127.0.0.1"):
            with self.subTest(host=host), self.assertRaises(DirectForgeDenied):
                routing(self.root, "stock_view", {"network": [host]})

    def test_missing_pinned_bundle_and_tampering(self):
        q = self.root / "qa" / "sales_handler"
        q.mkdir(parents=True)
        artifact = q / "regress.py"
        manifest = q / "manifest.sha256"
        body = b"fixture only\n"
        index = f"{sha256(body).hexdigest()}  regress.py\n".encode()
        pin = sha256(index).hexdigest()
        with self.assertRaises(DirectForgeDenied):
            checked_qa(self.root, pin)
        artifact.write_bytes(body)
        manifest.write_bytes(index)
        self.assertEqual(checked_qa(self.root, pin), {"regress.py": body})
        artifact.write_bytes(b"changed\n")
        with self.assertRaisesRegex(DirectForgeDenied, "artifact hash differs"):
            checked_qa(self.root, pin)
        manifest.write_bytes(f"{sha256(b'changed\n').hexdigest()}  regress.py\n".encode())
        with self.assertRaisesRegex(DirectForgeDenied, "manifest pin differs"):
            checked_qa(self.root, pin)


if __name__ == "__main__":
    unittest.main()
