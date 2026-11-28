"""Owned SKU slots, lifetime no-repeat rule and execution-time checks; no market calls."""
from copy import deepcopy
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from strategy.reactive import save
from strategy.validation_batch import status,problem,eligible
from strategy.buy_plan import action_problem,constrain
from test_shop_flow import context


class HeldInventoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        save(self.root/'agent.json',{'runtime':'four-role-shop-v1','purchase_validation':{
            'enabled':True,'mode':'held-skus','max_held_skus':5,'max_units_per_sku':1}})
        # Legacy duplicate purchases survive this policy change.
        self.buys={str(i):{'status':'confirmed','sku':'s'+str(i//2),'qty':1} for i in range(12)}
        save(self.root/'state/shop/purchases.json',self.buys)
        self.data={'observed_at':2000,'errors':[],'purchase_reconciliation':{'checked_at':2000,'acquired_units':12},
                   'money':{'pending_outgoing_wei':0},'service':{'unresolved':[]},
                   'units':[{'id':str(i),'sku':'s'+str(i//2),'available':False} for i in range(12)],
                   'launch':{'spent_credits':70000}}
        save(self.root/'state/shop/evidence.json',self.data)
        plan={'schema':1,'id':'old-plan','at':2000,'expires':9200,'baseline_spent':70000,'baseline_purchases':list(self.buys),
              'budget':80000,'inputs':[{'id':'q','text':'new product please','origin':'inbox','conversation':'c','at':2000,
                                       'candidates':[{'sku':'new'},{'sku':'s0'}]}],
              'targets':[{'sku':s,'qty':1,'min_grade':'B','max_total_credits':10000,'reason':'demand',
                          'sources':[{'id':'q','excerpt':'product'}]} for s in ('new','s0')]}
        save(self.root/'.local/buy-plan.json',plan)

    def test_current_five_is_full_four_allows_one_and_legacy_duplicates_are_kept(self):
        original=deepcopy(self.data)
        self.assertEqual(status(self.root,self.data,2001)['status'],'waiting_for_sales')
        self.data['units']=self.data['units'][:10]
        self.assertEqual(status(self.root,self.data,2001)['remaining_units'],0)
        # Selling only one duplicate doesn't free a SKU slot.
        self.data['units']=self.data['units'][:9]
        self.assertEqual(status(self.root,self.data,2001)['remaining_units'],0)
        self.data['units']=self.data['units'][:8]
        batch=status(self.root,self.data,2001)
        self.assertEqual(batch['remaining_units'],1);self.assertEqual(batch['held_units'],8)
        self.assertEqual(batch['acquired_units'],12)
        self.assertTrue(eligible(batch,'new'));self.assertFalse(eligible(batch,'s5'),'sold-out SKU stays consumed')
        self.assertIsNone(problem(self.root,'new',batch=batch))
        self.assertIn('quantity limit',problem(self.root,'s5',batch=batch))
        self.assertEqual(original['units'][0]['available'],False,'reservations count as owned')

    def test_stale_unknown_pending_or_mismatched_observations_block(self):
        self.data['units']=self.data['units'][:8]
        for case in ('stale','proof','pending','error','history'):
            d=deepcopy(self.data);buys=deepcopy(self.buys)
            if case=='stale':d['observed_at']=1000
            if case=='proof':d.pop('purchase_reconciliation')
            if case=='pending':d['money']['pending_outgoing_wei']=1
            if case=='error':d['errors']=['unverified']
            if case=='history':buys['new']={'status':'pending','sku':'new','qty':1}
            save(self.root/'state/shop/purchases.json',buys)
            self.assertEqual(status(self.root,d,2001)['status'],'blocked',case)
        save(self.root/'state/shop/purchases.json',self.buys)
        self.data['units']=[{'id':'x','sku':'unknown'}]
        self.assertEqual(status(self.root,self.data,2001)['remaining_units'],0)

    def test_quote_and_purchase_recheck_slots_old_plan_and_remaining_cash(self):
        with patch('strategy.observations.adapt_saved',side_effect=lambda root,data:self.data):
            for name in ('shop_supply_quote','shop_purchase'):
                self.assertIn('상한',action_problem(self.root,name,{'sku':'new','qty':1},2001))
            self.data['units']=self.data['units'][:8]
            for name in ('shop_supply_quote','shop_purchase'):
                self.assertIsNone(action_problem(self.root,name,{'sku':'new','qty':1},2001))
                self.assertIsNotNone(action_problem(self.root,name,{'sku':'s0','qty':1},2001))
            c=context(2001);c['quote_candidates']=[{'sku':'new'},{'sku':'s0'}]
            c['inventory_analysis'].update(max_supply_total_credits=80000,max_units_per_run=8)
            c['purchase_handoff']['quote']={'sku':'new','response':{'units':[{'grade':'B'}]}}
            self.data['launch']['spent_credits']=149980
            got=constrain(self.root,c,self.data,2001)
            self.assertEqual(got['inventory_analysis']['max_supply_total_credits'],20)
            self.assertEqual(got['inventory_analysis']['max_units_per_run'],1)
            self.assertEqual(got['quote_candidates'],[{'sku':'new'}])
            self.data['units'].append({'id':'extra','sku':'s4'})
            self.assertIsNotNone(action_problem(self.root,'shop_purchase',{'sku':'new','qty':1},2001),'slot filled after planning')

if __name__=='__main__':unittest.main()
