"""Finite live-trial acquisition and rejection recovery; no market or wallet calls."""
import json,tempfile
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch
from strategy.reactive import save
from strategy.validation_batch import status,problem
from strategy.buy_plan import normalize_sources,validate,constrain,action_problem
from shop_flow import ShopFlow
from test_shop_flow import context


class ValidationBatchTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        save(self.root/'agent.json',{'runtime':'four-role-shop-v1',
            'purchase_validation':{'enabled':True,'max_total_acquired_units':5}})
        self.bought={f'p{i}':{'status':'confirmed','qty':1,'sku':f'old{i}'} for i in range(2)}
        save(self.root/'state/shop/purchases.json',self.bought)
        self.inputs=[{'id':'q','text':'eggs now please','candidates':[{'sku':'eggs'}],
            'origin':'received_a2a','conversation':'c1','at':1999}]
        self.target={'sku':'eggs','qty':1,'max_total_credits':10000,'min_grade':'B','reason':'direct request',
            'sources':[{'id':'q','excerpt':'eggs now'}]}
        self.plan={'schema':1,'id':'p','at':1999,'expires':9199,'budget':141980,'baseline_spent':8020,
            'baseline_purchases':list(self.bought),'inputs':self.inputs,'targets':[self.target]}
        save(self.root/'.local/buy-plan.json',self.plan)

    def test_batch_counts_history_and_stops_after_three_more_even_after_sales_and_replanning(self):
        self.assertEqual(status(self.root)['remaining_units'],3)
        self.assertIsNone(action_problem(self.root,'shop_supply_quote',{'sku':'eggs'},2000))
        self.assertIsNotNone(problem(self.root,'old0'))
        for i in range(2,5):self.bought[f'p{i}']={'status':'confirmed','qty':1,'sku':f'new{i}'}
        save(self.root/'state/shop/purchases.json',self.bought)
        # Selling all units and a new hourly plan must NOT replenish the acquisition batch.
        save(self.root/'state/shop/evidence.json',{'units':[],'sales':[{'status':'settled'}]})
        self.plan['id']='new';self.plan['baseline_purchases']=list(self.bought)
        save(self.root/'.local/buy-plan.json',self.plan)
        self.assertEqual(status(self.root)['status'],'awaiting_sales_review')
        for name in ('shop_supply_quote','shop_purchase'):
            self.assertIn('Validation batch',action_problem(self.root,name,{'sku':'eggs','qty':1},2000))
        c=constrain(self.root,context(2000),{'launch':{'spent_credits':30000}},2000)
        self.assertEqual(c['inventory_analysis']['max_supply_total_credits'],0)
        self.assertEqual(c['inventory_analysis']['max_units_per_run'],0)
        self.assertEqual(c['quote_candidates'],[])
        self.assertIn('wait',ShopFlow(self.root).plan(c,{'stage':'ready'}, {'calls':[],'quotes':[]},2000))

    def test_expanded_batch_reopens_at_five_but_stops_at_eight_without_resetting_spend(self):
        save(self.root/'agent.json',{'runtime':'four-role-shop-v1',
            'purchase_validation':{'enabled':True,'max_total_acquired_units':8}})
        self.assertEqual(status(self.root)['remaining_units'],6)
        for i in range(2,8):
            self.bought[f'p{i}']={'status':'confirmed','qty':1,'sku':f'new{i}'}
            save(self.root/'state/shop/purchases.json',self.bought)
            self.assertEqual(status(self.root)['remaining_units'],7-i)
            blocked=action_problem(self.root,'shop_purchase',{'sku':'eggs','qty':1},2000)
            self.assertEqual(blocked is not None,i==7)
            if i==4:
                c=context(2000);c['inventory_analysis']['max_supply_total_credits']=150000
                c=constrain(self.root,c,{'launch':{'spent_credits':149980}},2000)
                self.assertEqual(c['inventory_analysis']['max_supply_total_credits'],20)
        self.assertEqual(status(self.root)['status'],'awaiting_sales_review')
        save(self.root/'agent.json',{'purchase_validation':{'enabled':True,'max_total_acquired_units':9}})
        self.assertEqual(status(self.root)['status'],'blocked')

    def test_two_per_sku_eight_distinct_and_sixteen_lifetime_survive_sale_and_new_plan(self):
        save(self.root/'agent.json',{'runtime':'four-role-shop-v1','purchase_validation':{
            'enabled':True,'max_total_acquired_units':16,'max_distinct_skus':8,'max_units_per_sku':2}})
        self.assertEqual(status(self.root)['remaining_units'],14)
        self.bought['egg1']={'status':'confirmed','sku':'eggs','qty':1}
        save(self.root/'state/shop/purchases.json',self.bought)
        self.assertIsNone(action_problem(self.root,'shop_purchase',{'sku':'eggs','qty':1},2000))
        self.assertIsNotNone(action_problem(self.root,'shop_purchase',{'sku':'eggs','qty':2},2000))
        self.bought['egg2']={'status':'confirmed','sku':'eggs','qty':1}
        save(self.root/'state/shop/purchases.json',self.bought)
        # Neither a fresh analyst baseline nor selling the two units grants a third.
        self.plan['baseline_purchases']=list(self.bought);save(self.root/'.local/buy-plan.json',self.plan)
        save(self.root/'state/shop/evidence.json',{'units':[],'sales':[{'status':'settled'}]})
        self.assertIn('quantity limit',action_problem(self.root,'shop_purchase',{'sku':'eggs','qty':1},2000))
        for i in range(5):self.bought[f'other{i}']={'status':'confirmed','sku':f'other{i}','qty':1}
        save(self.root/'state/shop/purchases.json',self.bought)
        self.assertEqual(len(status(self.root)['acquired_skus']),8)
        self.assertIn('distinct SKU',problem(self.root,'ninth'))
        self.assertIsNone(problem(self.root,'old0'))
        for sku,count in status(self.root)['acquired_by_sku'].items():
            if count==1:self.bought['second-'+sku]={'status':'confirmed','sku':sku,'qty':1}
        save(self.root/'state/shop/purchases.json',self.bought)
        self.assertEqual(status(self.root)['acquired_units'],16)
        self.assertEqual(status(self.root)['status'],'awaiting_sales_review')

    def test_second_held_unit_reaches_quote_evaluation_and_purchase_gate(self):
        from strategy.runtime import inventory_analysis,policy,purchase_policy_problem
        from strategy.demand import quote_candidates
        from test_launch import startup
        save(self.root/'agent.json',{'runtime':'four-role-shop-v1','purchase_validation':{
            'enabled':True,'max_total_acquired_units':16,'max_distinct_skus':8,'max_units_per_sku':2}})
        self.bought['egg1']={'status':'confirmed','sku':'eggs','qty':1}
        save(self.root/'state/shop/purchases.json',self.bought)
        d=startup(2000);d['launch'].update(acquired_units=3,purchased_skus=['old0','old1','eggs'],
            spent_credits=8020,capital_credits=5000000)
        d['money']['balance_wei']=5000000*d['money']['credit_wei']
        d['validation_batch']=status(self.root)
        d['units']=[{'id':'egg-unit','sku':'eggs','kind':'goods','grade':'B','grade_observed_at':2000,
            'cost':100,'storage_cost':0,'available':True,'supplied_at':1900,'supply_grade':'B','expires_at':None}]
        d['catalog']['eggs']={'kind':'goods','name':'eggs fixture','unit_cost_credits':100,
            'expected_net_profit_credits':10,'shelf_seconds':None}
        d['demand_signals']=[{'event_id':'e1','sku':'eggs','kind':'customer_request','at':1999,
            'source':'https://fixture.invalid','reactive':True,'request_count':2}]
        self.assertEqual([c['sku'] for c in quote_candidates(d,2000,policy()['shop'])],['eggs'])
        a=inventory_analysis(d,policy()['shop'],2000)
        self.assertEqual(a['status'],'advisory',a)
        self.assertEqual(a['targets'][0]['needed'],1)
        self.assertEqual(a['targets'][0]['available'],1)
        c=constrain(self.root,{'inventory_analysis':a,'quote_candidates':quote_candidates(d,2000),
            'workflow':a['workflow']},d,2000)
        self.assertGreater(c['inventory_analysis']['max_supply_total_credits'],0)
        self.assertIsNone(purchase_policy_problem({'sku':'eggs','qty':1,'request_id':'second'},c))
        self.bought['egg2']={'status':'confirmed','sku':'eggs','qty':1}
        save(self.root/'state/shop/purchases.json',self.bought);d['validation_batch']=status(self.root)
        self.assertEqual(quote_candidates(d,2000),[])
        a=inventory_analysis(d,policy()['shop'],2000)
        self.assertFalse(any(t['needed'] for t in a['targets']))
        self.assertIsNotNone(purchase_policy_problem({'sku':'eggs','qty':1,'request_id':'third'},
            {'inventory_analysis':a,'workflow':a['workflow']}))

    def test_unknown_or_pending_history_blocks_and_C_null_grades_cannot_get_budget(self):
        for grade,allowed in [('A',True),('B',True),('C',False),(None,False)]:
            c=context(2000);c['inventory_analysis']['max_supply_total_credits']=100000
            c['purchase_handoff']['quote']={'sku':'eggs','response':{'units':[{'grade':grade}]}}
            result=constrain(self.root,c,{'launch':{'spent_credits':8020}},2000)
            self.assertEqual(result['inventory_analysis']['max_supply_total_credits'],10000 if allowed else 0)
        self.bought['unknown']={'sku':'eggs','qty':1,'status':'pending'}
        save(self.root/'state/shop/purchases.json',self.bought)
        self.assertEqual(status(self.root)['status'],'blocked')
        (self.root/'state/shop/purchases.json').unlink()
        self.assertEqual(status(self.root)['status'],'blocked')

    def test_batch_pre_execution_denials_are_not_mistaken_for_financial_transactions(self):
        from strategy.purchased import preparation_rejection
        # 2026-12-01: an unlisted gate refusal ('Evaluate this exact saved quote before purchase') was read as
        # an unknown wallet action and stopped reconciliation. Any gate refusal is pre-wallet; a tool-shaped
        # result or another tool's text is not.
        for text in ('Evaluate this exact saved quote before purchase','No reconciled inventory analysis'):
            self.assertTrue(preparation_rejection({'action':'shop_purchase',
                'observation':'{"ok": false, "error": "Purchase blocked by local policy: '+text+'"}'}))
        self.assertFalse(preparation_rejection({'action':'shop_purchase',
            'observation':'{"ok": false, "error": "Purchase blocked by local policy: x", "result": {"status": "confirmed"}}'}))
        self.assertFalse(preparation_rejection({'action':'shop_purchase','observation':'{"ok": true, "error": "Purchase blocked by local policy: x"}'}))
        self.assertFalse(preparation_rejection({'action':'shop_checkout','observation':'{"ok": false, "error": "Purchase blocked by local policy: x"}'}))
        from strategy.validation_batch import BATCH_BLOCKS
        for error in BATCH_BLOCKS:
            self.assertTrue(preparation_rejection({'action':'shop_purchase',
                'observation':json.dumps({'ok':False,'error':error})}))
        self.assertFalse(preparation_rejection({'action':'shop_purchase',
            'observation':json.dumps({'ok':False,'error':'Validation batch: unrelated execution failure'})}))

    def test_duplicate_valid_excerpts_count_once_but_bad_second_excerpt_is_not_discarded(self):
        target=deepcopy(self.target);target['sources'].append({'id':'q','excerpt':'now please'})
        normal=normalize_sources([target],self.inputs)
        self.assertEqual(len(normal[0]['sources']),1)
        validate(normal,self.inputs,141980)
        target['sources'][1]['excerpt']='invented request'
        with self.assertRaises(ValueError):normalize_sources([target],self.inputs)

    def test_new_plan_reopens_valuation_but_not_physical_failures_or_expired_quote(self):
        flow=ShopFlow(self.root);c=context(2000)
        c['analyst_plan']={'id':'new','at':1999,'targets':[self.target]}
        c['purchase_handoff']['quote']={'sku':'eggs','qty':1,'response':{'quote':'q1','units':[{'grade':'B','kind':'goods'}]},'remaining_seconds':70}
        state={'calls':[],'quotes':[],'evaluation':{'at':1900,'quote':'q1','plan_id':'old',
            'result':{'status':'rejected','reason':'no_same_grade_public_sale'}}}
        self.assertEqual(flow.plan(c,{'stage':'ready'},state,2000)['action'],'shop_quote_evaluate')
        state['evaluation']['result']['reason']='quote_mismatch'
        self.assertIn('wait',flow.plan(c,{'stage':'ready'},state,2000))
        state['evaluation']['result']['reason']='no_same_grade_public_sale'
        c['purchase_handoff']['quote']['remaining_seconds']=3
        self.assertIn('wait',flow.plan(c,{'stage':'ready'},state,2000))

    def test_batch_retries_next_window_but_same_window_failure_stays_bounded(self):
        flow=ShopFlow(self.root);c=context(2000);c['quote_candidates']=[{'sku':'eggs'}]
        c['validation_batch']=status(self.root)
        state={'calls':[],'quotes':[],'rejections':{'eggs':{'at':1950,'reason':'nonpositive_profit','window':'old'}}}
        self.assertEqual(flow.plan(c,{'stage':'ready'},state,2000)['action'],'shop_supply_quote')
        state['rejections']['eggs']['window']='858'
        self.assertIn('wait',flow.plan(c,{'stage':'ready'},state,2000))

if __name__=='__main__':unittest.main()
