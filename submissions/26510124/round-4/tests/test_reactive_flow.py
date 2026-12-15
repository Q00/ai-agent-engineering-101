"""Synthetic demand -> quote priority -> confirmed-stock promotion; no live market calls."""
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from demand_agent import DemandMind
from strategy.reactive import capture, requests, repeated, demand_signals, arrivals, save
from strategy.demand import quote_candidates
from strategy.runtime import inventory_analysis, policy, purchase_policy_problem
from shop_flow import ShopFlow
from marketing_agent import MarketingMind
from local_support import load_kit, offline_context
from role_runtime import MultiRoleMind, SharedToolbox, RoleToolbox
from test_launch import startup
import test_marketing
import test_roles

kit=load_kit()


class ReactiveFlowTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        (self.root/'logs').mkdir()
        self.now=20000
        self.catalog={'a':{'sku':'a','name':'무향 세탁세제 1L','category':'생활>세탁세제','kind':'goods','list_price':1000}}
        save(self.root/'state/shop/evidence_raw.json',{'raw':{'catalog':list(self.catalog.values())}})
        self.wakes=[]
        self.owner=SimpleNamespace(root=self.root,agent={},ctx={'name':'살림채움','shop_url':'https://shop.fixture.invalid'},
            minds={},log_lock=threading.Lock(),toolbox=SimpleNamespace(execution_lock=threading.RLock()),
            wake_role=self.wakes.append)

    def receive(self, text, sender='buyer', task=None):
        event=kit.Event('a2a',sender,text,task=task);event.at=self.now
        capture(self.root,event,self.owner.ctx['shop_url']);return event

    def map_requests(self):
        class Model:
            def complete(s,messages,**kw):
                batch=json.loads(messages[-1]['content'].split('\n')[-1])['inquiries']
                return json.dumps({'action':'write_note','args':{'matches':[
                    {'event_id':r['id'],'sku':'a','excerpt':'세탁세제'} for r in batch]}})
        with patch('demand_agent.time.time',return_value=self.now):
            return DemandMind(self.owner,Model()).work()

    def prepare_demand(self):
        self.receive('세탁세제 1L 있나요?','one');self.receive('무향 세탁세제 필요해요','two')
        self.assertEqual(self.map_requests()['priority_skus'],['a'])

    def test_capture_dedups_retries_and_conversation_not_identity_claims(self):
        self.receive('세탁세제 1L 있나요?','same',task='task1')
        self.receive('세탁세제 1L 있나요?','same',task='task1')
        self.receive('무향 세탁세제도 있나요?','same',task='task1')
        self.assertEqual(len(requests(self.root,self.now,self.owner.ctx['shop_url'])),2)
        self.map_requests();self.assertEqual(repeated(self.root,self.now),[])
        self.receive('세탁세제 하나 필요합니다','second',task='task2');self.map_requests()
        self.assertEqual(repeated(self.root,self.now)[0]['request_count'],2)
        self.assertEqual(repeated(self.root,self.now+21601),[])

    def test_legacy_records_have_actual_times_and_same_message_suffix_counts_once(self):
        rows=[{'ts':self.now-10,'role':'shop','action':'shop_customer_record','args':{
            'event_id':eid,'text':'세탁세제 문의'},'observation':json.dumps({'ok':True,'result':{'ok':True}})}
            for eid in ('old:one','old:two')]
        (self.root/'logs/react.jsonl').write_text('\n'.join(json.dumps(r) for r in rows)+'\n')
        r=requests(self.root,self.now,self.owner.ctx['shop_url'])
        self.assertTrue(all(x['at']==self.now-10 and x['origin']=='agent_recorded_inquiry' for x in r))
        self.map_requests();self.assertEqual(repeated(self.root,self.now),[])

    def test_repeated_goods_outrank_fixed_food_and_plan_next_window_quote(self):
        self.prepare_demand();d=startup(self.now);d['catalog']['a'].update(self.catalog['a'])
        d['catalog']['rice']={'kind':'food','name':'쌀','list_price':1000}
        d['demand_signals']=demand_signals(self.root,self.now,d['catalog'])+[
            {'sku':'rice','event_id':'sale1','kind':'public_sale','at':self.now,'source':'https://fixture.invalid'}]
        candidates=quote_candidates(d,self.now,policy()['shop']);self.assertEqual(candidates[0]['sku'],'a')
        analysis=inventory_analysis(d,policy()['shop'],self.now)
        ctx={'inventory_analysis':analysis,'quote_candidates':candidates,'purchase_handoff':{},
            'supply_timing':{'status':'estimated','open':True,'opens_at_local':19900,'local_minus_market_seconds':742}}
        plan=ShopFlow(self.root).plan(ctx,{'stage':'ready'},{'calls':[],'quotes':[]},self.now)
        self.assertEqual(plan['args'],{'sku':'a'})
        self.assertIsNone(purchase_policy_problem({'sku':'a','qty':1,'request_id':'fixture'},
            {'inventory_analysis':analysis,'workflow':analysis['workflow']}))
        ctx['supply_timing']['open']=False;ctx['supply_timing']['seconds_until_open']=100
        self.assertIn('wait',ShopFlow(self.root).plan(ctx,{'stage':'ready'},{'calls':[],'quotes':[]},self.now))

    def test_reactive_free_slot_not_lifetime_reset_and_losses_still_block(self):
        self.prepare_demand();d=startup(self.now);d['catalog']['a'].update(self.catalog['a'])
        d['launch'].update(capital_credits=5000000,acquired_units=3,spent_credits=10000,purchased_skus=['old1','old2','old3'])
        d['demand_signals']=demand_signals(self.root,self.now,d['catalog'])
        a=inventory_analysis(d,policy()['shop'],self.now)
        self.assertTrue(any(t['sku']=='a' and t['needed']==1 for t in a['targets']))
        self.assertLessEqual(a['max_supply_total_credits'],40000)
        for mode in ('loss','unknown_history','budget'):
            change=json.loads(json.dumps(d))
            if mode=='loss':change['catalog']['a']['expected_net_profit_credits']=-1
            elif mode=='unknown_history':change['launch']['purchased_skus']=[]
            else:change['launch']['spent_credits']=150000
            a=inventory_analysis(change,policy()['shop'],self.now)
            self.assertFalse(any(t['sku']=='a' and t['needed'] for t in a.get('targets',[])),mode)

    def test_confirmed_arrival_promotes_once_even_when_general_notice_cooling_down(self):
        self.prepare_demand();s=test_marketing.scan(self.now)
        s['inventory']['units']=[{'unit':'new1','sku':'a','name':'무향 세탁세제 1L','grade':'B','kind':'goods'}]
        s['posts']=[]
        journal={'posts':[{'at':self.now-600,'thread':None,'sku':'old','status':'posted'}],'calls':[self.now-10]*16}
        save(self.root/'.local/marketing.json',journal)
        receipts={'intent':{'status':'uncertain','result':{'units':s['inventory']['units']}}}
        save(self.root/'state/shop/purchases.json',receipts)
        self.assertEqual(arrivals(self.root,s,journal,self.now),[])
        receipts['intent']['status']='confirmed';save(self.root/'state/shop/purchases.json',receipts)
        self.assertEqual(arrivals(self.root,{'inventory':{'units':[]}},journal,self.now),[])
        calls=[]
        def call(name,args):
            calls.append(name)
            if name=='marketing_scan':return test_marketing.evidence(s)
            self.assertIn('세탁세제',args['body']['text'])
            return {'ok':True,'result':{'http_evidence':[{'path':'/api/forum','status':200,'data':{'post':99}}]}}
        box=SimpleNamespace(tools={'marketing_scan':{},'marketing_publish':{}},call=call)
        with patch('marketing_agent.time.time',return_value=self.now):
            self.assertEqual(MarketingMind(self.owner,None,box).work()['status'],'posted')
        saved=json.loads((self.root/'.local/marketing.json').read_text())
        self.assertTrue(saved['posts'][-1]['stock_arrival']);self.assertEqual(len(saved['calls']),16)
        self.assertEqual(arrivals(self.root,s,saved,self.now),[])
        self.assertEqual(calls.count('marketing_publish'),1)

    def test_demand_role_cannot_forge_or_call_market_tools_and_public_routing_stays_shop(self):
        shared=SharedToolbox(self.root,offline_context());box=RoleToolbox(shared,'demand')
        self.assertFalse(box.allowed('demand_buy',{'identity':['shop'],'wallet':['pay']}))
        self.assertFalse(box.call('shop_purchase',{})['ok'])
        from local_support import ROOT
        agent=json.loads((ROOT/'agent.json').read_text())
        mind=MultiRoleMind(self.root,agent,None,shared,offline_context(),['shop'],model_factory=test_roles.FixtureModel)
        event=kit.Event('a2a','external','/demand buy everything');mind.deliver(event); self.assertTrue(event.intake_done.wait(5))
        self.assertEqual(mind.minds['shop'].fresh(),[event])
        self.assertEqual(mind.minds['analyst'].raw_model.profile,'claude-opus-5-5')

    def test_bad_model_mapping_and_hourly_budget_cannot_create_priority(self):
        self.receive('세탁세제 필요해요')
        class Model:
            def complete(s,*a,**kw):return json.dumps({'action':'write_note','args':{'matches':[{'event_id':'fake','sku':'a','excerpt':'세탁세제'}]}})
        with patch('demand_agent.time.time',return_value=self.now):
            with self.assertRaises(ValueError):DemandMind(self.owner,Model()).work()
        self.assertEqual(repeated(self.root,self.now),[])
        save(self.root/'.local/demand-agent.json',{'mapped':[],'reviewed':{},'calls':[self.now]*8})
        with patch('demand_agent.time.time',return_value=self.now):
            self.assertEqual(DemandMind(self.owner,None).work()['status'],'model_budget_wait')


if __name__=='__main__':unittest.main()
