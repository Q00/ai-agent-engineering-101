import unittest

from digest import s_score


class CashBasisNoteTest(unittest.TestCase):
    def test_score_distinguishes_watchdog_total_from_decision_metric(self):
        first = dict(ts=1796311801, rank=6, cash=681856, stock_cost=430552)
        last = dict(ts=1796322001, rank=6, n=52, start=5000000,
                    cash=703140, balance=5703140, stock_cost=412001)
        score = "\n".join(s_score("ctx", {"watchdog": {"first": first, "last": last}}, []))
        self.assertIn("| cash + stock at cost | 6,112,408 | 6,115,141 | +2,733 |", score)
        self.assertIn("include the starting 5,000,000 credits", score)
        self.assertIn("cash_plus_stock excludes starting credits", score)
