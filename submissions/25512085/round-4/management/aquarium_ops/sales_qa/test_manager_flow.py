"""Local replay against the Git blob that matches Aquarium, never the shop."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import manager_flow as flow

ROUND=Path(__file__).resolve().parents[3]


class Manager(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files={p:(ROUND/"kit"/p).read_bytes().replace(b"\r\n",b"\n")
                   for p in ("agent_kit.py","onj_turn.py","forge_runner.py")}
        cls.logic=subprocess.check_output(["git","show","8503b6c:submissions/25512085/round-4/tools/sales_handler/logic.py"])
        if not flow.digest(cls.logic).startswith("819c0abe74debbda"):
            raise ValueError("different fixture")

    def test_real_dispatch_and_attachment(self):
        with tempfile.TemporaryDirectory() as d:
            result=flow.run(self.files,self.logic,Path(d))
            self.assertEqual(result["failed"],[])
            self.assertEqual((result["cases"],result["attached"]),(10,3))

    def test_missing_attachment_detected(self):
        files=dict(self.files)
        files["agent_kit.py"]=files["agent_kit.py"].replace(
            b'await up.add_artifact(parts=[new_data_part(answer["data"])], name="data")',b"pass")
        with tempfile.TemporaryDirectory() as d:
            result=flow.run(files,self.logic,Path(d))
            self.assertFalse(result["passed"])
            self.assertEqual(set(result["failed"]),flow.POSITIVE)

    def test_mispriced_item_detected(self):
        with tempfile.TemporaryDirectory() as d:
            changed=self.logic.replace(b'"price": int(price),',b'"price": int(price)+1,')
            result=flow.run(self.files,changed,Path(d))
            self.assertFalse(result["passed"])
            self.assertIn("purchase",result["failed"])
