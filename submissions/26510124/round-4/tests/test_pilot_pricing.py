"""Resale-derived caps, not arbitrary budget slices; all checks are offline."""
import json,tempfile
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import unittest
from strategy.buy_plan import pricing_cap,price_targets,valid_plan,constrain
from strategy.runtime import policy
from shop_flow import ShopFlow
from test_shop_flow import context,Model


class PricingTests(unittest.TestCase):
    def test_resale_cap_accounts_for_fees_profit_risk_storage_and_gas(self):
        costs={'seller_bps':100,'seller_fixed':10,'storage_bps':100,'gas_credits':100}
        p={'expected_sale_price':20000,'basis':'discounted catalog estimate backed by repeated requests'}
        cap=pricing_cap(p,costs)
        # 20000 - 210 selling fees - 1000 profit - 1000 risk - 100 gas, then storage.
        self.assertEqual(cap,17690*10000//10100)
        self.assertLess(pricing_cap(p,dict(costs,gas_credits=500)),cap)
        self.assertLess(pricing_cap(dict(p,expected_sale_price=15000),costs),cap)
        inputs=[{'candidates':[{'sku':'x','list_price':20000}]}]
        target={'sku':'x','qty':1,'min_grade':'B','pricing':p,'max_total_credits':999999}
        self.assertEqual(price_targets([target],inputs,costs)[0]['max_total_credits'],cap)
        with self.assertRaises(ValueError):price_targets([dict(target,pricing=dict(p,expected_sale_price=20001))],inputs,costs)
        self.assertEqual(policy()['shop']['sales_first']['max_total_spend_credits'],150000)
        self.assertEqual(policy()['shop']['sales_first']['max_distinct_skus'],8)

    def test_quote_deadline_is_checked_after_model_latency(self):
        with tempfile.TemporaryDirectory() as tmp:
            flow=ShopFlow(tmp);c=context(2000);c['supply_timing']['closes_at_local']=2030
            box=type('Box',(),{'tools':{'shop_supply_quote':{'perm':{},'description':'synthetic'}}})()
            class Slow(Model):
                def complete(self,*a,**kw):
                    clock[0]=2031;return super().complete(*a,**kw)
            clock=[2000]
            with patch('shop_flow.time.time',side_effect=lambda:clock[0]):
                result=json.loads(flow.complete(Slow(),[{'role':'system','content':'fixture'}],box,c,{'stage':'ready'}))
            self.assertEqual(result['action'],'sleep')
            self.assertEqual(flow.state(2031)['quotes'],[],'expired model output cannot authorize a request')

    def test_plan_recomputes_caps_and_actual_grade_controls_execution_budget(self):
        costs={'seller_bps':100,'seller_fixed':10,'storage_bps':100,'gas_credits':100}
        inputs=[{'id':'request1','text':'want eggs','conversation':'c1','origin':'inbox','at':1000,
                 'candidates':[{'sku':'x','list_price':20000}]}]
        targets=price_targets([{'sku':'x','qty':1,'min_grade':'B','reason':'trial demand',
            'pricing':{'expected_sale_price':20000,'basis':'repeat demand'},
            'sources':[{'id':'request1','excerpt':'eggs'}]}],inputs,costs)
        plan={'schema':2,'id':'p1','at':1000,'expires':8200,'baseline_spent':0,'budget':150000,
              'targets':targets,'inputs':inputs,'pricing_context':costs}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'.local').mkdir();p=root/'.local/buy-plan.json'
            (root/'agent.json').write_text(json.dumps({'runtime':'four-role-shop-v1'}))
            p.write_text(json.dumps(plan));self.assertIsNotNone(valid_plan(root,1001))
            for grade,allowed in [('B',True),('C',False),(None,False)]:
                ctx={'inventory_analysis':{'max_supply_total_credits':150000,'max_units_per_run':1},
                     'purchase_handoff':{'quote':{'sku':'x','response':{'units':[{'grade':grade}]}}}}
                got=constrain(root,ctx,{'launch':{'spent_credits':0}},1001)
                self.assertEqual(got['inventory_analysis']['max_supply_total_credits'],
                    targets[0]['max_total_credits'] if allowed else 0)
            plan['targets'][0]['max_total_credits']+=1;p.write_text(json.dumps(plan))
            self.assertIsNone(valid_plan(root,1001),'Edited caps cannot bypass the resale-price calculation')

if __name__=='__main__':unittest.main()
