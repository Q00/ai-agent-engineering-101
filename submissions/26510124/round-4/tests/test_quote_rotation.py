"""No market I/O: rejected-quote rotation must not abandon any payment attempt."""
from copy import deepcopy
import json,tempfile,threading
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from quote_rotation import replaceable,prepare_replacement
from shop_flow import ShopFlow
from role_runtime import RoleToolbox
from test_shop_flow import context


class RotationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.c=context(2000);self.c['workflow']={'restock_allowed':True}
        self.q={'status':'quoted','http_status':402,'sku':'eggs','qty':1,'observed_at':1980,'expires_at':2100,
                'response':{'quote':'q1','expires_in':120,'total':10000,'units':[{'sku':'eggs','grade':'B','kind':'food','expires_at':200000,'cost':10000}]}}
        self.c['purchase_handoff']={'quote':dict(self.q,remaining_seconds=100,evaluation_quote=None),
            'evidence':{'market_clock':{'local_at':1990,'market_at':1248},'observed_at':1990,'service':{'checked_at':1990,'unresolved':[]},'money':{'pending_outgoing_wei':0}}}
        self.state={'calls':[],'quotes':[{'at':1980,'sku':'eggs','window':'858'}],
                    'evaluation':{'quote':'q1','at':1995,'result':{'status':'rejected','reason':'nonpositive_profit'}},
                    'rejections':{'eggs':{'at':1995,'reason':'nonpositive_profit','window':'858'}}}
        self.c['supply_timing'].update(seconds_until_close=100)
        self.write('state/shop/supply_quote.json',self.q);self.write('state/shop/purchases.json',{})
        self.write('.local/shop-flow.json',self.state)
        (self.root/'.local/wallet-attempts.jsonl').write_text('')
        self.prep={'stage':'ready','missing':[],'tool_repairs':[]}

    def write(self,name,value):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value));return p

    def test_rejected_quote_selects_next_candidate_immediately_and_archives_original(self):
        original=(self.root/'state/shop/supply_quote.json').read_bytes()
        flow=ShopFlow(self.root)
        move=flow.plan(self.c,self.prep,self.state,2000)
        self.assertEqual(move['action'],'shop_supply_quote');self.assertEqual(move['args'],{'sku':'rice'})
        self.assertEqual((self.root/'state/shop/supply_quote.json').read_bytes(),original,'planning is read-only')
        self.assertIsNone(prepare_replacement(self.root,self.c,'rice',2000))
        retired=json.loads((self.root/'state/shop/supply_quote.json').read_text())
        self.assertEqual(retired['status'],'rejected');self.assertEqual(retired['response'],self.q['response'])
        archives=list((self.root/'.local/rejected-quotes').glob('*.json'));self.assertEqual(len(archives),1)
        self.assertEqual(json.loads(archives[0].read_text())['quote'],self.q)
        self.assertEqual(json.loads((self.root/'state/shop/purchases.json').read_text()),{})
        # A generated quote tool can now replace status=rejected; no forged payment or timeout clearance.

    def test_generated_evaluator_acceptance_cannot_bypass_five_percent_or_stall_next_candidate(self):
        from strategy.buy_plan import PROFIT_REJECTION
        from strategy.purchased import preparation_rejection
        self.state['evaluation']['result']={'status':'evaluated'}
        self.write('.local/shop-flow.json',self.state)
        self.c['purchase_handoff']['quote']['evaluation_quote']='q1'
        self.c['purchase_profit_check']={'quote':'q1','status':'rejected','reason':PROFIT_REJECTION,
                                         'max_total_credits':9500}
        move=ShopFlow(self.root).plan(self.c,self.prep,self.state,2000)
        self.assertEqual(move['action'],'shop_supply_quote')
        self.assertEqual(move['args']['sku'],'rice')
        self.assertEqual(replaceable(self.root,self.c,2000)['evaluation']['source'],'harness_profit_cap')
        self.assertEqual(replaceable(self.root,self.c,2000),replaceable(self.root,self.c,2001),
                         'archive-first retries must have a stable rejection record')
        # Known no-effect policy refusal must not poison reconciliation history.
        self.assertTrue(preparation_rejection({'action':'shop_purchase',
            'observation':{'ok':False,'error':'Purchase blocked by local policy: '+PROFIT_REJECTION}}))
        c=deepcopy(self.c);c['purchase_profit_check']['max_total_credits']=20000
        self.assertIsNone(replaceable(self.root,c,2000),'rejected label alone is not enough')
        (self.root/'.local/wallet-attempts.jsonl').write_text(json.dumps(
            {'id':'p','tool':'shop_purchase','state':'started','at':1999})+'\n')
        self.assertIsNone(replaceable(self.root,self.c,2000),'uncertain payment cannot be rotated away')
        self.assertIn('wait',ShopFlow(self.root).plan(self.c,self.prep,self.state,2000))

    def test_hard_quality_filter_skips_without_evaluator_and_never_abandons_payment(self):
        for change in ({'grade':'C'},{'grade':None},{'expires_at':1258+86400},{'expires_at':None}):
            self.q['response']['units'][0].update(grade='B',expires_at=200000,**{})
            self.q['response']['units'][0].update(change)
            self.c['purchase_handoff']['quote']['response']=deepcopy(self.q['response'])
            self.write('state/shop/supply_quote.json',self.q)
            self.write('.local/shop-flow.json',{'calls':[],'quotes':[]})
            move=ShopFlow(self.root).plan(self.c,self.prep,{'calls':[],'quotes':[]},2000)
            self.assertEqual(move['action'],'shop_supply_quote');self.assertEqual(move['args']['sku'],'rice')
            self.assertIsNone(prepare_replacement(self.root,self.c,'rice',2000))
            archive=list((self.root/'.local/rejected-quotes').glob('*.json'))
            self.assertEqual(len(archive),1)
            self.assertEqual(json.loads(archive[0].read_text())['evaluation']['source'],'harness_purchase_quality')
            archive[0].unlink()  # Synthetic fixture reset only.
        self.write('state/shop/supply_quote.json',self.q)
        self.write('state/shop/purchases.json',{'r':{'status':'paying','quote':'q1'}})
        self.assertIsNone(replaceable(self.root,self.c,2000))

    def test_paid_uncertain_missing_or_mismatched_evidence_cannot_rotate(self):
        for case in ('pending','incident','stale','purchase','paid_quote','attempt','bad_journal','missing_journal',
                     'wrong_quote','not_rejected','unknown_reason','forged_quality_marker','requesting','uncertain'):
            with self.subTest(case=case):
                c=deepcopy(self.c);q=deepcopy(self.q);state=deepcopy(self.state);purchases={}
                journal=self.root/'.local/wallet-attempts.jsonl';journal.write_text('')
                if case=='pending':c['purchase_handoff']['evidence']['money']['pending_outgoing_wei']=1
                if case=='incident':c['purchase_handoff']['evidence']['service']['unresolved']=[{'kind':'uncertain_payment'}]
                if case=='stale':c['purchase_handoff']['evidence']['service']['checked_at']=1000
                if case=='purchase':purchases={'r':{'status':'paying','quote':'q2'}}
                if case=='paid_quote':purchases={'r':{'status':'confirmed','quote':'q1'}}
                if case=='attempt':journal.write_text(json.dumps({'id':'new','state':'started','tool':'shop_purchase','at':1985})+'\n')
                if case=='bad_journal':journal.write_text('bad json')
                if case=='missing_journal':journal.unlink()
                if case=='wrong_quote':state['evaluation']['quote']='other'
                if case=='not_rejected':state['evaluation']['result']['status']='evaluated'
                if case in ('unknown_reason','forged_quality_marker'):state['evaluation']['result']['reason']='stale_snapshot'
                if case=='forged_quality_marker':state['evaluation']['source']='harness_purchase_quality'
                if case in ('requesting','uncertain'):q['status']=case
                self.write('state/shop/supply_quote.json',q);self.write('state/shop/purchases.json',purchases)
                self.write('.local/shop-flow.json',state)
                self.assertIsNone(replaceable(self.root,c,2000))
                self.assertIsNotNone(prepare_replacement(self.root,c,'rice',2000))
                self.assertEqual(json.loads((self.root/'state/shop/supply_quote.json').read_text()),q)
                self.assertFalse((self.root/'.local/rejected-quotes').exists())

    def test_a_paid_and_confirmed_quote_does_not_stand_in_the_way_of_the_next_lot(self):
        # 2026-12-04 14:18: eggs paid at 14:17, the second quote of the window was refused as "preserve it".
        original=self.write('state/shop/supply_quote.json',self.q).read_bytes()
        self.write('state/shop/purchases.json',{'flow-q1':{'status':'confirmed','sku':'eggs','qty':1,'quote':'q1'}})
        self.assertIsNone(prepare_replacement(self.root,self.c,'eggs',2000),'the same product again')
        self.assertIsNone(prepare_replacement(self.root,self.c,'rice',2000))
        self.assertEqual((self.root/'state/shop/supply_quote.json').read_bytes(),original,'the paid quote is not archived as rejected')
        self.assertFalse((self.root/'.local/rejected-quotes').exists())
        for row in ({'status':'paying','sku':'eggs','quote':'q1'},{'status':'confirmed','sku':'eggs','quote':'other'},{'status':'confirmed','sku':'rice','quote':'q1'}):
            self.write('state/shop/purchases.json',{'r':row})
            self.assertIsNotNone(prepare_replacement(self.root,self.c,'eggs',2000),row)

    def test_closed_window_same_sku_and_three_quote_limit_remain(self):
        self.assertIsNotNone(prepare_replacement(self.root,self.c,'eggs',2000))
        c=deepcopy(self.c);c['supply_timing']['open']=False
        self.assertIsNotNone(prepare_replacement(self.root,c,'rice',2000))
        flow=ShopFlow(self.root);self.assertIn('wait',flow.plan(c,self.prep,self.state,2000))
        state=deepcopy(self.state);state['quotes'] += [{'at':1990,'sku':s,'window':'858'} for s in ('a','b')]
        self.assertIn('wait',flow.plan(self.c,self.prep,state,2000))
        c=deepcopy(self.c);c['quote_candidates']=[{'sku':'eggs'}]
        self.assertIn('wait',flow.plan(c,self.prep,self.state,2000))

    def test_execution_gate_rechecks_under_lock_before_quote_tool(self):
        calls=[]
        def invoke(name,args):
            self.assertEqual(name,'shop_supply_quote')
            self.assertEqual(json.loads((self.root/'state/shop/supply_quote.json').read_text())['status'],'rejected')
            calls.append(name);return {'ok':True,'result':{'status':'quoted'}}
        shared=SimpleNamespace(root=self.root,execution_lock=threading.RLock(),
            tools={'shop_supply_quote':{'perm':{'identity':['shop'],'wallet':[],'write':[]}}},
            safety=SimpleNamespace(gate=lambda *a:None),call=invoke,repair_budget=SimpleNamespace(observed=lambda *a:None))
        box=RoleToolbox(shared,'inventory')
        # The stock brakes have their own tests; here they find nothing to object to, then refuse once.
        with patch('role_runtime.role_context',return_value=json.dumps(self.c)),patch('role_runtime.time.time',return_value=2000), \
                patch('strategy.stock_brake.check',return_value='Stock brake: fixture'):
            self.assertEqual(box.call('shop_supply_quote',{'sku':'rice'}),{'ok':False,'error':'Stock brake: fixture'})
        self.assertEqual(calls,[])
        with patch('role_runtime.role_context',return_value=json.dumps(self.c)),patch('role_runtime.time.time',return_value=2000), \
                patch('strategy.stock_brake.check',return_value=None):
            self.assertTrue(box.call('shop_supply_quote',{'sku':'rice'})['ok'])
            # Direct model tool calls also respect the persistent interval.
            self.assertIn('Quote cooldown',box.call('shop_supply_quote',{'sku':'rice'})['error'])
            # A new payment attempt AFTER planning prevents the second tool invocation.
            self.write('state/shop/supply_quote.json',self.q);self.write('.local/shop-flow.json',self.state)
            (self.root/'.local/wallet-attempts.jsonl').write_text(json.dumps({'id':'new','state':'started','tool':'shop_purchase','at':1999})+'\n')
            self.assertFalse(box.call('shop_supply_quote',{'sku':'rice'})['ok'])
        self.assertEqual(calls,['shop_supply_quote'])

if __name__=='__main__':unittest.main()
