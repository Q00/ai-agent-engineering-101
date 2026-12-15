import json
import pathlib
import tempfile
import unittest

import digest


class ScoreBoundaryTest(unittest.TestCase):
    def test_uses_matching_minute_when_boundary_tick_was_written_early(self):
        last = {"ts": 1796386801, "rank": 1, "n": 52, "cash": 711561}
        boundary = {"ts": last["ts"] - 10800 - 1, "rank": 8, "cash": 776175}
        first = dict(boundary, ts=boundary["ts"] + 600, cash=760146)
        measure = {"hours": 3, "watchdog": {"first": first, "last": last}}
        with tempfile.TemporaryDirectory() as root:
            state = pathlib.Path(root) / "watchdog_state_6h.jsonl"
            state.write_text("".join(json.dumps(row) + "\n" for row in (boundary, first, last)))
            result = "\n".join(digest.s_score(root, measure, []))
        self.assertIn("| cash (book) | 776,175 | 711,561 | -64,614 |", result)
