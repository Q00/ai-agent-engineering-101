import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

MEASURE = Path(__file__).resolve().parents[2] / "measure.py"


class AlertWindow(unittest.TestCase):
    def test_watchdog_lists_only_alerts_in_window(self):
        with tempfile.TemporaryDirectory(prefix="r4meta-alert-") as directory:
            root = Path(directory) / "r4-v1"
            meta = root / "meta"
            meta.mkdir(parents=True)
            (root / "agent" / "tools").mkdir(parents=True)
            (root / "run.log").touch()
            now = time.time()
            alerts = [{"ts": now + offset, "id": label} for offset, label in [
                (-4 * 3600, "old"), (-60, "current"), (60, "future")
            ]]
            (meta / "alerts.jsonl").write_text(
                "".join(json.dumps(alert) + "\n" for alert in alerts)
            )
            result = subprocess.run(
                [sys.executable, str(MEASURE), "3"],
                capture_output=True, text=True, env=dict(os.environ, HOME=directory)
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            watchdog = json.loads(result.stdout.strip().splitlines()[-1])["watchdog"]
            self.assertEqual([alert["id"] for alert in watchdog["alerts"]], ["current"])
