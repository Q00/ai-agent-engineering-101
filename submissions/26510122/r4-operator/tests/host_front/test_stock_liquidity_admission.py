from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

OPERATOR = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(OPERATOR / "src/r4_operator_host"), str(OPERATOR / "kit")]

from forge_runner import parse_permission
from stock_liquidity_admission import verify_stock_liquidity


class StockLiquidityAdmissionTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.folder = self.root / "tools/stock_procurement"
        self.folder.mkdir(parents=True)
        self.approval = self.root / "host_inputs/stock-liquidity-admission.json"
        self.approval.parent.mkdir()
        self.tool = {"dir": self.folder, "version": 10}
        self.permission = """name: stock_procurement
version: 10
permission:
  network: [market.ourolabs.ai, rpc-testnet.maroo.io]
  write: [state/r4-benefits]
  identity: [shop]
  wallet: [pay]
  pay_limit: 2000000
  timeout: 155
"""
        (self.folder / "logic.py").write_text("pass")
        (self.folder / "test.py").write_text("pass")
        self.seal(self.permission)

    def seal(self, permission):
        (self.folder / "permission.yml").write_text(permission)
        pins = {name: sha256((self.folder / name).read_bytes()).hexdigest()
                for name in ("logic.py", "test.py", "permission.yml")}
        receipt = self.folder / "forge.json"
        receipt.write_text(json.dumps({"tool":"stock_procurement", "version":10, "sha256":pins}))
        if self.approval.exists():
            self.approval.chmod(0o600)
        self.approval.write_text(json.dumps({
            "schema":"r4-stock-liquidity-admission.v1", "tool":"stock_procurement", "version":10,
            "files":pins | {"forge.json":sha256(receipt.read_bytes()).hexdigest()},
        }))
        self.approval.chmod(0o400)

    def test_exact_stock_authority(self):
        self.assertTrue(verify_stock_liquidity(self.root, self.tool, parse_permission))

    def test_even_pinned_authority_cannot_widen_unrelated_permissions(self):
        for changed in (self.permission.replace("2000000", "2000001"),
                        self.permission.replace("155", "180"),
                        self.permission.replace("rpc-testnet.maroo.io", "example.com"),
                        self.permission + "  handles: [a2a]\n"):
            self.seal(changed)
            with self.assertRaises(ValueError):
                verify_stock_liquidity(self.root, self.tool, parse_permission)

    def test_mutation_and_unprotected_admission_are_rejected(self):
        (self.folder / "logic.py").write_text("pass # changed")
        with self.assertRaises(ValueError):
            verify_stock_liquidity(self.root, self.tool, parse_permission)
        self.seal(self.permission)
        self.approval.chmod(0o600)
        with self.assertRaises(ValueError):
            verify_stock_liquidity(self.root, self.tool, parse_permission)
