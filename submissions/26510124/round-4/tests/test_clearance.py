"""Staged sale floors retain holding costs before late/urgent liquidation."""
import unittest
from strategy.runtime import inventory_seller_terms, policy
from strategy.economy import current_product


class ClearanceTests(unittest.TestCase):
    def sample(self, hours=6):
        now=300000
        unit={'id':'u','sku':'rice','kind':'food','cost':5882,'storage_cost':800,
              'storage_cost_basis':'lifetime_upper_bound','acquisition_overhead_credits':206,
              'grade':'B','grade_observed_at':now,'supplied_at':now-hours*3600,'expires_at':now+864000}
        data={'fees':{'seller_bps':100,'seller_fixed':210},'rules':{'storage_per_day_bps':1200},'sales':[]}
        return unit,data,now

    def test_six_hours_and_before_twenty_four_keep_normal_margin(self):
        for hours in (6,23.999):
            u,d,now=self.sample(hours);terms=inventory_seller_terms(u,d,policy()['shop'],now)
            self.assertNotIn('clearance',terms)
            self.assertEqual(terms['margin_percent'],5)
            p=terms['price_floor']
            self.assertGreater(p-p//100-210,current_product(u,d['rules'],now)['cost'])

    def test_twenty_four_to_forty_eight_recovers_storage_then_liquidates(self):
        cfg=policy()['shop']
        for hours in (24,47.999):
            u,d,now=self.sample(hours);terms=inventory_seller_terms(u,d,cfg,now)
            self.assertEqual(terms['clearance']['stage'],'holding_cost_recovery')
            p=terms['price_floor'];cost=current_product(u,d['rules'],now)['cost']
            self.assertGreaterEqual(p-p//100-210,cost)
            self.assertEqual(terms['margin_percent'],0)
            self.assertEqual(terms['opening_price'],p)
        u,d,now=self.sample(48);terms=inventory_seller_terms(u,d,cfg,now)
        self.assertEqual(terms['clearance']['stage'],'liquidation')
        p=terms['price_floor'];self.assertGreaterEqual(p-p//100-210,u['cost']+206)
        self.assertLess(p-p//100-210,current_product(u,d['rules'],now)['cost'])
        u['storage_cost']=20000
        self.assertEqual(inventory_seller_terms(u,d,cfg,now)['price_floor'],p)

    def test_storage_reserve_stops_growing_after_six_hours(self):
        costs=[]
        for hours in (1,6,30):
            u,d,now=self.sample(hours);u['storage_cost']=0
            costs.append(current_product(u,d['rules'],now)['cost'])
        self.assertLess(costs[0],costs[1])
        self.assertEqual(costs[1],costs[2])
        self.assertEqual(costs[1],5882+206+(5882*1200*21600+863999999)//864000000)
        # A verified paid allocation above the reserve is still preserved.
        u,d,now=self.sample(30);u['storage_cost']=800
        self.assertEqual(current_product(u,d['rules'],now)['cost'],5882+206+800)

    def test_recent_sales_delay_clearance_but_imminent_expiry_overrides(self):
        u,d,now=self.sample(49);cfg=policy()['shop']
        d['sales']=[{'sku':'rice','status':'settled','at':now-20}]
        self.assertNotIn('clearance',inventory_seller_terms(u,d,cfg,now))
        u['supplied_at']=now-100;u['expires_at']=now+7200
        self.assertEqual(inventory_seller_terms(u,d,cfg,now)['clearance']['reason'],'expiring_food')
        for changes in ({'expires_at':now},{'grade_observed_at':now-121}):
            with self.assertRaises(ValueError):inventory_seller_terms(dict(u,**changes),d,cfg,now)

    def test_goods_follow_same_stages_with_verified_grade(self):
        for hours,grade,stage in ((6,'A',None),(24,'A','holding_cost_recovery'),(48,'B','liquidation')):
            u,d,now=self.sample(hours);u.update(kind='goods',supply_grade='A',grade=grade,expires_at=None)
            d['rules']['goods_hold_seconds']=172800
            self.assertEqual(inventory_seller_terms(u,d,policy()['shop'],now).get('clearance',{}).get('stage'),stage)


if __name__=='__main__':unittest.main()
