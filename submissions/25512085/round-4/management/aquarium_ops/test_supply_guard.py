import json
import unittest
from supply_guard import inspect_journal


def event(stage, **extras):
    return (json.dumps(dict(stage=stage, **extras)) + "\n").encode()


class JournalTests(unittest.TestCase):
    def test_keeps_history_and_live_attempts(self):
        old = event("start", window=[4, 100, 210])
        live = event("start", window=[4, 99900, 100100])
        pay = event("pay", window=[4, 100, 210], quote="q", wei=50)
        confirmed = event("confirmed", quote="q")
        info, new = inspect_journal(old + pay + confirmed + live, 100000)
        self.assertEqual(new, pay + confirmed + live)
        self.assertEqual(info["archived_starts"], 1)
        self.assertEqual(info["pending"], 0)
        self.assertEqual(inspect_journal(old + pay, 100000)[0]["pending"], 1)
        for blob in [pay + pay, confirmed, pay[:-1], pay + confirmed * 2, event("unknown")]:
            with self.assertRaises(ValueError):
                inspect_journal(blob, 100000)
