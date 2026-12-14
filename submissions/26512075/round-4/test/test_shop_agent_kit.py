"""Run with python -B test/test_shop_agent_kit.py from round-4."""
from pathlib import Path
import subprocess
import sys
import unittest


class ShopKitIntegrationTest(unittest.TestCase):
    def check_kit(self, mode):
        # Both kits use the same module names and shop_agent replaces several globals.
        probe = Path(__file__).resolve().with_name("_shop_kit_probe.py")
        result = subprocess.run(
            [sys.executable, "-IB", str(probe), mode],
            cwd=probe.parents[1], timeout=30, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        print(result.stdout, end="", flush=True)

    def test_default_entrypoint(self):
        self.check_kit("default")

    def test_shared_kit_compatibility(self):
        self.check_kit("shared")


if __name__ == "__main__":
    unittest.main(verbosity=2)
