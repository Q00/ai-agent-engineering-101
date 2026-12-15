import unittest

from pricing import minimum_price


class PriceFloorTests(unittest.TestCase):
    def test_documented_floors_and_one_credit_below(self):
        for cost, buyer, expected in [
            (90_000, "customer", 99_900),
            (90_000, "agent", 101_848),
            (100_000, "customer", 111_000),
            (100_000, "agent", 113_141),
        ]:
            with self.subTest(cost=cost, buyer=buyer):
                floor = minimum_price(cost, buyer)
                self.assertEqual(floor, expected)
                for price in (floor - 1, floor):
                    profit = price - cost
                    if buyer == "agent":
                        profit -= price // 100 + 210
                    target = 118 if buyer == "agent" else 110
                    self.assertEqual(profit * 1000 >= cost * target, price == floor)

    def test_customer_fraction_rounds_up(self):
        self.assertEqual(minimum_price(1, "customer"), 2)

    def test_agent_fee_variants_against_exhaustive_search(self):
        for cost in range(1, 101):
            for fee_bps, network in [(0, 0), (100, 420), (250, 7), (1250, 1)]:
                with self.subTest(cost=cost, fee_bps=fee_bps, network=network):
                    # Independent oracle: inspect every integer quote from zero.
                    expected = next(
                        p for p in range(500)
                        if (p - p * fee_bps // 10_000 - network // 2 - cost) * 1000
                        >= cost * 118
                    )
                    self.assertEqual(
                        minimum_price(cost, "agent", fee_bps=fee_bps, network_cost=network),
                        expected,
                    )
