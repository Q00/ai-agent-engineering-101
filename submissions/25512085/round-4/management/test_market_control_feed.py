from datetime import datetime, timezone
import unittest

from market_control_feed import project


class FeedTest(unittest.TestCase):
    now = 1795674550
    def frame(self, role, out, revision="a", **extra):
        return dict(role=role, output=out, snapshot_id="b"*64, through_seq=123,
                    generated_at=datetime.fromtimestamp(self.now, timezone.utc).isoformat(),
                    revision=revision*64, **extra)

    def test_projection_only_aggregate_and_requires_parent_revisions(self):
        t = datetime.fromtimestamp(self.now, timezone.utc).isoformat()
        sku = "G12345678"
        o = self.frame("market_observer", dict(households=[{"wallet":"private", "text":"never copy"}],
            clock=dict(village_observed_at=t,village_fresh=True,world_part="밤",weather="비"),
            coverage=dict(registered_households=500,in_town_count=100,matched_profiles=499,ledger_observed_at=t),
            market_forecast_baseline=[dict(sku=sku,product_name="두유",settlements_2h=5,households_2h=4)]))
        inv = self.frame("inventory_payment", {}, "c")
        act = dict(sku=sku,name="두유",forecast_households=5,own_public_units=2)
        op = self.frame("operations_agent", dict(report=dict(household_snapshot_current=True),
            stock_actions=[act,dict(act,forecast_households=4)],advice=dict(status="selected",selection=dict(act,next_step="observe"))),
            parents=dict(market_observer="a"*64, inventory_payment="c"*64))
        f = project(o, inv, op, self.now)
        self.assertEqual(f["demand"][0]["households"], 5)
        self.assertEqual(f["pipeline"]["operations"], "matched")
        self.assertEqual(f["pipeline"]["execution"], "unconfirmed")
        self.assertEqual(f["market_sales"][0]["settled"], 5)
        self.assertIsNone(f["inquiries"])
        self.assertNotIn("never copy", str(f))
        inv["revision"] = "d"*64
        g = project(o, inv, op, self.now)
        self.assertEqual(g["pipeline"]["operations"], "unconfirmed")
        self.assertFalse(g["demand"])
        self.assertIsNone(g["pipeline"]["decision"])

    def test_expired_observer_and_stale_sources(self):
        t = datetime.fromtimestamp(self.now-301, timezone.utc).isoformat()
        o = self.frame("market_observer", dict(clock=dict(village_observed_at=t,village_fresh=True,weather="비"),
                                              coverage=dict(in_town_count=100)))
        self.assertIsNone(project(o, {}, {}, self.now)["coverage"]["in_town"])
        with self.assertRaises(ValueError):
            project(o, {}, {}, self.now+301)
