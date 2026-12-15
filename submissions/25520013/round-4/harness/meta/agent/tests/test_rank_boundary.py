import unittest
from unittest.mock import patch

import digest


class RankBoundaryTest(unittest.TestCase):
    def test_rank_flag_uses_the_same_boundary_tick_as_score(self):
        boundary = dict(ts=10801, rank=5)
        inside = dict(ts=11401, rank=6)
        last = dict(ts=21601, rank=8)
        measurement = dict(hours=3, watchdog=dict(first=inside, last=last))

        with patch.object(digest, "rows", return_value=(boundary, inside, last)):
            flags = digest.flags("ctx", measurement, {})

        self.assertEqual(
            tuple(flags), ("F1: rank fell from 5 to 8 inside the window (watchdog ticks)",)
        )
