import threading
"""Model-scripted flow tests. No live network, funds or real model are used."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from shop_flow import ShopFlow, preserve_ledger, GUIDE
from role_runtime import PolicyModel, kit


class Model:
    health = {}
    def __init__(self, wrong=None): self.calls, self.wrong = [], wrong
    def complete(self, messages, **kwargs):
        self.calls.append(messages)
        task = json.loads(messages[-1]['content'].split('\n')[-1])['next_step']
        return json.dumps({'thought': 'SCRIPTED harness flow', 'action': self.wrong or task['action'], 'args': task['args']})


def context(now):
    return {'inventory_analysis': {'status': 'advisory', 'targets': [], 'max_supply_total_credits': 0,
        'sales_first': {'name': 'pilot', 'remaining_spend_credits': 41980},
        'initial_stock': {'remaining_units': 1}},
        'purchase_handoff': {'quote': None},
        'quote_candidates': [{'sku': 'eggs'}, {'sku': 'rice'}],
        'supply_timing': {'status': 'estimated', 'open': True, 'opens_at_local': 1600,
                         'local_minus_market_seconds': 742, 'seconds_until_open': 0}}


class FlowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name); self.flow = ShopFlow(self.root)
        names = ['shop_evidence', 'shop_recent_ledger', 'shop_supply_quote', 'shop_quote_evaluate', 'shop_purchase']
        self.box = SimpleNamespace(tools={name: {'perm': {'wallet': ['pay'] if name=='shop_purchase' else []},
             'description': 'SCRIPTED fixture'} for name in names})
        self.prep = {'stage': 'ready', 'missing': [], 'tool_repairs': []}
        self.messages = [{'role': 'system', 'content': kit.WORLD}, {'role': 'user', 'content': 'OLD false permanent checkout ban'}]
        self.clock = patch('shop_flow.time.time', return_value=2000); self.clock.start(); self.addCleanup(self.clock.stop)

    def file(self, name, data):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data));return p

    def test_missing_payment_target_does_not_block_no_payment_quote(self):
        c=context(2000);model=Model()
        result=json.loads(self.flow.complete(model,self.messages,self.box,c,self.prep))
        self.assertEqual(result['action'],'shop_supply_quote')
        self.assertEqual(result['args'],{'sku':'eggs'})
        self.assertEqual(model.calls[0][0],self.messages[0])
        self.assertNotIn('OLD false',str(model.calls))
        self.assertIn('41980',str(model.calls))
        self.assertFalse((self.root/'state').exists(), 'planning cannot run market tools or write financial state')

    def test_next_window_checks_untried_products_before_repeating_the_first_three(self):
        c=context(2000)
        c['validation_batch']={'mode':'held-skus','enabled':True}
        c['quote_candidates']=[{'sku':sku} for sku in ('a','b','c','d','e')]
        state=self.flow.state(2000)
        state['quotes']=[{'sku':sku,'at':1750+i,'window':'older'} for i,sku in enumerate('abc')]
        self.assertEqual(self.flow.next_quote(c,state,2000)['args']['sku'],'d')
        state['quotes'].append({'sku':'d','at':2000,'window':'858'})
        self.assertEqual(self.flow.next_quote(c,state,2001)['args']['sku'],'e')

    def test_rpc_failure_is_refreshed_not_cleared_and_retries_are_bounded_across_restart(self):
        prep=dict(self.prep,stage='repair_evidence',evidence_issues=['fields: missing gas'])
        self.file('state/shop/evidence.json',{'errors':['rpc gas: missing result'],'money':{'gas_reserve_wei':None}})
        model=Model()
        for at in (2000,2020,2040):
            with patch('shop_flow.time.time',return_value=at):
                result=json.loads(ShopFlow(self.root).complete(model,self.messages,self.box,context(at),prep))
                self.assertEqual(result['action'],'shop_evidence')
        with patch('shop_flow.time.time',return_value=2060):
            self.assertIsNone(ShopFlow(self.root).complete(model,self.messages,self.box,context(2060),prep))
        self.assertEqual(len(model.calls),3)
        self.assertIsNone(json.loads((self.root/'state/shop/evidence.json').read_text())['money']['gas_reserve_wei'])

    def test_saved_quote_runs_recent_sales_evaluation_then_exact_purchase_without_waiting_for_window(self):
        c=context(2000);c['supply_timing']['open']=False
        q={'sku':'eggs','qty':1,'response':{'quote':'q-1','units':[{'grade':'B','kind':'goods'}]},'remaining_seconds':100,'evaluation_quote':None}
        c['purchase_handoff']['quote']=q
        state=self.flow.state(2000)
        self.assertEqual(self.flow.plan(c,self.prep,state,2000)['action'],'shop_recent_ledger')
        self.file('state/shop/evidence_raw.json',{'ledger_observed_at':2000})
        self.assertEqual(self.flow.plan(c,self.prep,state,2000)['action'],'shop_quote_evaluate')
        q['evaluation_quote']='q-1';c['inventory_analysis'].update(max_supply_total_credits=10000,targets=[{'sku':'eggs','needed':1}])
        result=json.loads(self.flow.complete(Model(),self.messages,self.box,c,self.prep))
        self.assertEqual(result['action'],'shop_purchase')
        self.assertEqual(result['args'],{'sku':'eggs','qty':1,'request_id':'flow-q-1'})

    def test_a_paid_quote_is_finished_and_the_next_lot_is_drawn_in_the_same_window(self):
        c=context(2000)
        c['purchase_handoff']['quote']={'sku':'eggs','qty':1,'remaining_seconds':5,'evaluation_quote':'q-1',
                                        'response':{'quote':'q-1','total':1000,'units':[{'sku':'eggs','grade':'B'}]}}
        self.file('state/shop/supply_quote.json',{'status':'quoted','sku':'eggs','response':{'quote':'q-1'}})
        self.file('state/shop/purchases.json',{'flow-q-1':{'status':'paying','sku':'eggs','qty':1}})
        state=self.flow.state(2000)
        self.assertIn('too close to expiry',self.flow.plan(c,self.prep,state,2000)['reason'],'an unconfirmed payment still waits')
        self.file('state/shop/purchases.json',{'flow-q-1':{'status':'confirmed','sku':'eggs','qty':1}})
        step=self.flow.plan(c,self.prep,state,2000)
        self.assertEqual((step['action'],step['args']['sku']),('shop_supply_quote','eggs'))
        self.assertEqual(c['purchase_handoff']['quote']['response']['quote'],'q-1','the caller context is not rewritten')

    def test_rejected_quote_not_replaced_and_uncertain_quote_not_retried(self):
        self.file('state/shop/supply_quote.json',{'qty':1,'response':{'quote':'q-1','units':[{'grade':'B','kind':'goods'}]}})
        self.flow.feedback('shop_quote_evaluate',{'ok':True,'result':{'status':'rejected','reason':'food_shelf'}})
        c=context(2000);c['purchase_handoff']['quote']={'qty':1,'response':{'quote':'q-1','units':[{'grade':'B','kind':'goods'}]},'remaining_seconds':80}
        result=self.flow.plan(c,self.prep,self.flow.state(2000),2000)
        self.assertIn('wait',result)
        c['purchase_handoff']['quote']=None
        self.file('state/shop/supply_quote.json',{'status':'uncertain'})
        self.assertIsNone(self.flow.plan(c,self.prep,self.flow.state(2000),2000))

    def test_window_uses_market_time_and_repeat_quote_cap_survives_offset_refresh(self):
        c=context(2000)
        self.flow.complete(Model(),self.messages,self.box,c,self.prep)
        c['supply_timing']['opens_at_local']+=0.1;c['supply_timing']['local_minus_market_seconds']+=0.1
        with patch('shop_flow.time.time',return_value=2020):
            move=json.loads(ShopFlow(self.root).complete(Model(),self.messages,self.box,c,self.prep))
        self.assertEqual(move['args']['sku'],'rice')
        state=self.flow.state(2020)
        self.assertIn('wait',self.flow.plan(c,self.prep,state,2020),'same SKU must not be repeatedly quoted in a window')
        c['supply_timing'].update(open=False,seconds_until_open=17)
        self.assertEqual(self.flow.plan(c,self.prep,state,2020)['wait'],17)

    def test_limits_real_incidents_wrong_actions_and_corrupt_state_fail_closed(self):
        c=context(2000)
        for field,val in [('remaining_units',0)]:
            bad=deepcopy(c);bad['inventory_analysis']['initial_stock'][field]=val
            self.assertIsNone(self.flow.plan(bad,self.prep,self.flow.state(2000),2000))
        self.assertIsNone(self.flow.plan(c,dict(self.prep,stage='recover'),self.flow.state(2000),2000))
        result=json.loads(self.flow.complete(Model('shop_purchase'),self.messages,self.box,c,self.prep))
        self.assertEqual(result['action'],'sleep','quote turn must not turn into a payment')
        self.flow.path.write_text('corrupt')
        model=Model();self.assertEqual(json.loads(self.flow.complete(model,self.messages,self.box,c,self.prep))['action'],'sleep')
        self.assertFalse(model.calls)

    def test_quote_pacing_persists_and_rate_limit_does_not_consume_useful_quota(self):
        c=context(2000)
        move=json.loads(self.flow.complete(Model(),self.messages,self.box,c,self.prep))
        self.assertEqual(move['args']['sku'],'eggs')
        self.flow.quote_started(2000)
        self.assertEqual(ShopFlow(self.root).quote_wait(2005),6)
        self.assertEqual(self.flow.plan(c,self.prep,self.flow.state(2005),2005)['wait'],6)
        self.flow.feedback('shop_supply_quote',{'ok':True,'result':{
            'status':'rate_limited','sku':'eggs','response':{'wait':17}}})
        restarted=ShopFlow(self.root)
        self.assertEqual(restarted.quote_wait(2010),8)
        state=restarted.state(2018)
        self.assertEqual(restarted.plan(c,self.prep,state,2018)['args']['sku'],'eggs')
        state['quotes']=state['quotes']*6
        self.assertIn('Six total',restarted.plan(c,self.prep,state,2018)['reason'])
        self.assertFalse((self.root/'state').exists(),'Pacing cannot mutate financial state')

    def test_held_skus_mode_draws_more_lots_per_window_within_market_pacing(self):
        c=context(2000);c['validation_batch']={'enabled':True,'mode':'held-skus','status':'acquiring'}
        window=str(1600-742)
        def state(quotes,rejections=None,age=200):
            # age: seconds since each quote; the market keeps a quote (and its lot) for 120 s.
            return {'calls':[],'quotes':[{'at':2000-age+i,'window':window,'sku':sku,'status':status}
                                         for i,(sku,status) in enumerate(quotes)],'rejections':rejections or {}}
        plan=lambda st,**kw:self.flow.next_quote(c,st,2000,**kw)
        # A SKU whose lot was rejected in this window may be drawn again once that quote has expired.
        rejected={'eggs':{'at':1995,'reason':'over_max_total','plan_id':None,'window':window}}
        self.assertEqual(plan(state([('eggs','quoted')],rejected))['args']['sku'],'rice')
        self.assertEqual(plan(state([('eggs','quoted'),('rice','quoted')],rejected))['args']['sku'],'eggs')
        # While the earlier quote is still waiting the market would return the very same lot.
        self.assertIn('No untried',plan(state([('eggs','quoted'),('rice','quoted')],rejected,age=100))['reason'])
        self.assertEqual(plan(state([('eggs','quoted')],rejected,age=100))['args']['sku'],'rice')
        # 2026-12-03: a lot that was paid for is no longer waiting at the market, so its SKU can be drawn again at once.
        self.file('state/shop/supply_quote.json',{'sku':'eggs','response':{'quote':'q-1'}})
        self.file('state/shop/purchases.json',{'flow-q-1':{'status':'paying','sku':'eggs','qty':1}})
        self.assertIn('No untried',plan(state([('eggs','quoted'),('rice','quoted')],age=100))['reason'])
        self.file('state/shop/purchases.json',{'flow-q-1':{'status':'confirmed','sku':'eggs','qty':1}})
        self.assertEqual(plan(state([('eggs','quoted'),('rice','quoted')],age=100))['args']['sku'],'eggs')
        # Another product not yet drawn in this window goes first, unless the bought one is selling fast.
        self.assertEqual(plan(state([('eggs','quoted')],age=100))['args']['sku'],'rice')
        self.file('.local/price-ladder.json',{'levels':{'eggs:B':{'percent':67}},'units':{},'history':[]})
        self.assertEqual(plan(state([('eggs','quoted')],age=100))['args']['sku'],'eggs')
        for name in ('state/shop/supply_quote.json','state/shop/purchases.json','.local/price-ladder.json'):(self.root/name).unlink()
        # Never the lot just rejected, back to back.
        self.assertEqual(plan(state([('eggs','quoted'),('rice','quoted')],rejected),exclude={'eggs'})['args']['sku'],'rice')
        # A rejection that is about the SKU itself still waits out the window.
        other={'eggs':{'at':1995,'reason':'invalid_plan_price','plan_id':None,'window':window}}
        self.assertEqual(plan(state([('eggs','quoted'),('rice','quoted')],other))['args']['sku'],'rice')
        # Three lots per SKU, eight valid quotes and twelve attempts per window.
        self.assertEqual(plan(state([('eggs','quoted')]*3+[('rice','quoted')]*2))['args']['sku'],'rice')
        self.assertIn('No untried',plan(state([('eggs','quoted')]*3+[('rice','quoted')]*3))['reason'])
        c['quote_candidates']=[{'sku':k} for k in 'abcd']
        self.assertEqual(plan(state([(k,'quoted') for k in 'abcdabc']))['args']['sku'],'d')
        self.assertIn('8 quote attempts',plan(state([(k,'quoted') for k in 'abcdabcd']))['reason'])
        self.assertIn('12 total',plan(state([('a','rate_limited')]*12))['reason'])
        # Market pacing is untouched: the 11-second spacing still applies between draws.
        st=state([('a','quoted')]);st['quote_not_before']=2007
        self.assertEqual(plan(st)['wait'],7)
        # Legacy modes keep three quotes and one lot per SKU.
        c['validation_batch']={'enabled':True,'status':'acquiring'}
        self.assertIn('Three quote',plan(state([(k,'quoted') for k in 'abc']))['reason'])
        self.assertEqual(plan(state([('a','quoted')]))['args']['sku'],'b')

    def test_complete_ledger_preserved_separately_and_recent_page_cannot_claim_completeness(self):
        before={'observed_at':1900,'reconciliation':{'ledger_complete':True},
                'raw':{'ledger':[{'seq':i,'data':{}} for i in range(1,1001)]}}
        recent=[{'seq':i,'data':{}} for i in range(700,1100)]
        after=deepcopy(before);after['raw']['ledger']=recent;after['ledger_observed_at']=2000
        p=self.file('state/shop/evidence_raw.json',after)
        preserve_ledger(before,p);saved=json.loads(p.read_text())
        self.assertEqual(saved['raw']['ledger'],before['raw']['ledger'])
        self.assertEqual(saved['raw']['recent_ledger'],recent)
        self.assertEqual(saved['ledger_observed_at'],1900)
        self.assertEqual(saved['recent_ledger_observed_at'],2000)
        self.assertTrue(saved['reconciliation']['ledger_complete'])
        self.assertEqual(saved['observed_at'],1900,'recent page never refreshes financial timestamps')
        after['raw']['ledger'][0]['data']={'changed':True};p.write_text(json.dumps(after))
        with self.assertRaises(ValueError):preserve_ledger(before,p)

    def test_pending_customer_keeps_message_history_and_gets_real_execution_contract(self):
        shared=SimpleNamespace(execution_lock=threading.RLock(),safety=SimpleNamespace(status=lambda tools,**kwargs:dict(self.prep)),
            evidence_guard=SimpleNamespace(installed=lambda tool:None), safety_failure=None,ctx={'market':'https://fixture.invalid'},
            repair_budget=SimpleNamespace(status=lambda:{'backoff':False}))
        self.box.shared=shared
        class Reply:
            def complete(s,messages,**kwargs):s.messages=messages;return json.dumps({'action':'reply','args':{'text':'fixture'}})
        shared.tools=self.box.tools
        model=Reply();policy=PolicyModel(model,self.root,'shop',self.box);policy.has_pending=lambda:True
        with patch('role_runtime.role_context',return_value=json.dumps(context(2000))), \
             patch.object(policy.shop_flow,'complete',side_effect=AssertionError('customer comes first')):
            policy.complete(self.messages)
        self.assertIn('OLD false',str(model.messages),'customer context must not be dropped')
        self.assertIn(GUIDE,model.messages[-1]['content'])


if __name__=='__main__':unittest.main()
