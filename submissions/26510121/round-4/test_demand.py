import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
import random
import unittest

from shop.demand import category_of, fit, predict, score


def village(part, weather="맑음", payday=False, market_day=False, weekday="월요일"):
    return {"part": part, "weather": weather, "payday": payday, "market_day": market_day, "weekday": weekday}


class DemandTests(unittest.TestCase):
    def simulate(self, buckets, seed=7):
        """Rice sells 3x faster at '아침' than at '밤', and twice as fast on payday; tofu is flat."""
        rng = random.Random(seed)
        rows = []
        for i in range(buckets):
            part = ("아침", "점심 무렵", "저녁", "밤")[i % 4]
            payday = i % 10 == 0
            rice = 2.0 * {"아침": 1.5, "점심 무렵": 1.0, "저녁": 1.0, "밤": 0.5}[part] * (2 if payday else 1)
            tofu = 1.0 * {"아침": 1.5, "점심 무렵": 1.0, "저녁": 1.0, "밤": 0.5}[part] * (2 if payday else 1)
            draw = lambda rate: sum(rng.random() < rate / 20 for _ in range(20))
            rows.append({"context": village(part, payday=payday), "sales": {"식품>쌀": draw(rice), "식품>두부": draw(tofu)}})
        return rows

    def test_learns_time_of_day_and_payday_effects(self):
        model = fit(self.simulate(400))
        morning = predict(model, village("아침"))["식품>쌀"]["rate"]
        night = predict(model, village("밤"))["식품>쌀"]["rate"]
        self.assertGreater(morning / night, 2.2)              # true ratio 3
        paid = predict(model, village("점심 무렵", payday=True))["식품>쌀"]["rate"]
        plain = predict(model, village("점심 무렵"))["식품>쌀"]["rate"]
        self.assertGreater(paid / plain, 1.5)                 # true ratio 2
        self.assertGreater(model["base"]["식품>쌀"], model["base"]["식품>두부"])

    def test_rare_context_moves_the_forecast_only_a_little(self):
        rows = self.simulate(200)
        rows.append({"context": village("아침", weather="태풍"), "sales": {"식품>쌀": 0, "식품>두부": 0}})
        model = fit(rows)
        storm = predict(model, village("아침", weather="태풍"))["식품>쌀"]["rate"]
        clear = predict(model, village("아침"))["식품>쌀"]["rate"]
        self.assertGreater(storm / clear, 0.7)                # one empty bucket is not proof that storms kill demand

    def test_forecasts_are_scored_and_the_80_percent_interval_is_honest(self):
        rows = self.simulate(600, seed=3)
        model = fit(rows[:500])
        hits = [score(predict(model, row["context"]), row["sales"])["coverage"] for row in rows[500:]]
        self.assertGreater(sum(hits) / len(hits), 0.7)
        self.assertIsNone(score({}, {}))

    def test_category_is_the_first_two_levels_of_the_catalog_path(self):
        self.assertEqual(category_of({"category": "식품>채소>잎채소", "kind": "food"}), "식품>채소")
        self.assertEqual(category_of({"kind": "goods"}), "goods")


if __name__ == "__main__":
    unittest.main()
