"""Market-clock representative prices and preservation across observation refreshes."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch
from strategy.sale_reference import recent_reference
from shop_flow import finish_observation
import test_inventory_observation_handoff as observation_fixture


class SaleReferenceTests(unittest.TestCase):
    def test_recent_prices_use_market_clock_lower_median_and_distinct_observations(self):
        raw={'observed_at':2000,'restock_received_at':2000,'raw':{'restock':{'round':4,'now':1258},'ledger':[]}}
        def sale(seq,price,ts,shop='s1'):
            return {'kind':'settle','seq':seq,'ts':ts,'data':{'sku':'x','grade':'B','amount':price,'shop':shop}}
        raw['raw']['ledger']=[sale(1,1000,-200000),sale(2,14000,1200),sale(3,15000,1210,'s2'),sale(4,16000,1220)]
        self.assertEqual(recent_reference(raw,'x','B',2001),{'sale_seqs':[4,3,2],'sale_seq':3,'actual_sale_price':15000})
        raw['raw']['ledger'].extend([deepcopy(raw['raw']['ledger'][-1])]*8)
        self.assertEqual(recent_reference(raw,'x','B',2001)['actual_sale_price'],15000)
        raw['raw']['ledger'].append(sale(4,19000,1220))
        with self.assertRaises(ValueError):recent_reference(raw,'x','B',2001)


class ReferenceRefreshTests(unittest.TestCase):
    setUp=observation_fixture.ObservationHandoffTests.setUp
    write=observation_fixture.ObservationHandoffTests.write
    snapshots=observation_fixture.ObservationHandoffTests.snapshots
    load=observation_fixture.ObservationHandoffTests.load
    evaluated=observation_fixture.ObservationHandoffTests.evaluated

    def test_new_recent_price_reference_forces_re_evaluation_but_same_reference_survives(self):
        before=self.evaluated();b=before['catalog']['eggs']['estimate_basis']
        b.update(pricing_profile='turnover-v1',gas_reserve_credits=1,sale_reference='recent-v1',
                 source='recent_public_sales',sale_seqs=[1],actual_sale_price=15000,plan_id='plan')
        raw=deepcopy(self.raw);raw['restock_received_at']=2000;raw['raw']['restock']={'round':4,'now':1258}
        raw['raw']['ledger'][0].update(ts=1200);raw['raw']['ledger'][0]['data']['shop']='shop1'
        raw['raw']['catalog'][0]['list_price']=20000
        inputs=[{'id':'1','conversation':'c','origin':'inbox','at':1950,'text':'eggs please',
                 'candidates':[{'sku':'eggs','list_price':20000}]}]
        target={'sku':'eggs','qty':1,'max_total_credits':12000,'reason':'demand',
                'pricing':{'expected_sale_price':18000,'basis':'public sales'},'sources':[{'id':'1','excerpt':'eggs'}]}
        self.write('.local/buy-plan.json',{'schema':1,'id':'plan','at':1970,'expires':9170,'baseline_spent':0,
            'budget':150000,'targets':[target],'inputs':inputs})
        normalized=dict(self.e,validation_batch={'enabled':True})
        self.snapshots(raw=raw)
        with patch('strategy.runtime.read_evidence',return_value=normalized):finish_observation(self.root,before,1999.8,2040)
        self.assertIn('eggs',self.load('state/shop/evidence.json')['catalog'])
        raw['raw']['ledger'].append({'seq':2,'kind':'settle','ts':1260,
                                     'data':{'sku':'eggs','grade':'B','amount':11000,'shop':'shop2'}})
        self.snapshots(raw=raw)
        with patch('strategy.runtime.read_evidence',return_value=normalized):finish_observation(self.root,before,1999.8,2040)
        self.assertEqual(self.load('state/shop/evidence.json')['catalog'],{})

if __name__=='__main__':unittest.main()
