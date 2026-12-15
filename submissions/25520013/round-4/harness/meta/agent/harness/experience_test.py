import unittest

from harness import diagnose, experience, metrics


class TestExperience(unittest.TestCase):
    def test_matured_buys_keep_units_and_sample_counts(self):
        key = ("창 열림·재고 30 미만", "buy")
        record = {"bought": 3, "sold_24h": 2, "margins": [200, 400], "cash_1h": 600}
        table, text = experience.summarize({key: [record] * 4})
        self.assertEqual(table[0]["n"], 4)
        self.assertIn("아직 모름", text[0])
        table, text = experience.summarize({key: [record] * 5})
        self.assertIn("10/15개 67%", text[0])
        self.assertIn("n=10개", text[0])
        self.assertIn("n=5", text[0])

    def test_timed_out_call_followed_by_decision_is_counted(self):
        data = {
            "look": [{"ts": 100, "opens_at": 100}],
            "react": [
                {"ts": 101, "action": "look", "observation": "OK\n공급 열림 89초 남음"},
                {"ts": 110, "action": "price", "observation": "FAIL: HTTP 503"},
                {"ts": 112, "action": "customers", "observation": "OK"},
            ],
        }
        result = diagnose.audit(data, 210)
        counts = metrics.band(data, 100, 210)
        self.assertEqual(counts["decisions"], 2)
        self.assertEqual(counts["windows_missed"], 1)
        self.assertEqual(counts["ignored_failures"], 1)
        self.assertEqual(result["decision_intervals"][0]["seconds"], 2)


if __name__ == "__main__":
    unittest.main()
