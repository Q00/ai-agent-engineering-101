import unittest
from strategy.runtime import inventory_seller_terms, policy


class ClearanceTests(unittest.TestCase):
    def sample(self):
        now=30000
        unit={'id':'u','sku':'rice','kind':'food','cost':5882,'storage_cost':800,
              'acquisition_overhead_credits':1,'grade':'C','grade_observed_at':now,
              'supplied_at':1000,'expires_at':60000}
        data={'fees':{'seller_bps':100,'seller_fixed':210},'rules':{'storage_per_day_bps':1200},'sales':[]}
        return unit,data,now

    def test_old_unsold_stock_opens_at_purchase_and_fees_without_accumulating_storage(self):
        u,d,now=self.sample();cfg=policy()['shop']
        terms=inventory_seller_terms(u,d,cfg,now)
        self.assertEqual(terms['price_floor'],6155)
        self.assertEqual(terms['opening_price'],terms['price_floor'])
        self.assertEqual(terms['margin_percent'],0)
        u['storage_cost']=2000
        self.assertEqual(inventory_seller_terms(u,d,cfg,now)['price_floor'],6155)
        self.assertGreaterEqual(6155-62-210,5883)

    def test_new_or_recently_sold_product_keeps_normal_policy_and_grade_checks(self):
        u,d,now=self.sample();cfg=policy()['shop']
        d['sales']=[{'sku':'rice','status':'settled','at':now-20}]
        self.assertNotIn('clearance',inventory_seller_terms(u,d,cfg,now))
        d['sales']=[];u['supplied_at']=now-100
        self.assertNotIn('clearance',inventory_seller_terms(u,d,cfg,now))
        u['grade_observed_at']=now-61
        with self.assertRaises(ValueError):inventory_seller_terms(u,d,cfg,now)
