"""Offline regression: refresh between ledger/evaluation must not lose provenance."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from shop_flow import ShopFlow, finish_observation
from role_runtime import RoleToolbox
from test_shop_flow import context


class ObservationHandoffTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.e={'observed_at':2000,'errors':[], 'catalog':{},
                'fees':{'seller_bps':100,'seller_fixed':10},
                'rules':{'storage_per_day_bps':100},
                'money':{'gas_reserve_wei':100,'credit_wei':1000}}
        self.raw={'observed_at':2000,'reconciliation':{'ledger_complete':True},
                  'raw':{'ledger':[{'seq':1,'kind':'settle','data':
                       {'sku':'eggs','grade':'B','amount':15000}}],
                         'catalog':[{'sku':'eggs','kind':'goods'}]}}
        self.flow=ShopFlow(self.root)
        self.prep={'stage':'ready','missing':[],'tool_repairs':[]}
        self.quote={'status':'quoted','http_status':402,'sku':'eggs','qty':1,'observed_at':1980,
                    'response':{'quote':'q1','expires_in':120,'total':10000,
                                'units':[{'sku':'eggs','grade':'B','kind':'goods','cost':10000}]}}
        self.write('state/shop/supply_quote.json',self.quote)

    def write(self,name,data):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data));return p

    def snapshots(self,e=None,raw=None):
        self.write('state/shop/evidence.json',self.e if e is None else e)
        self.write('state/shop/evidence_raw.json',self.raw if raw is None else raw)

    def load(self,name):return json.loads((self.root/name).read_text())

    def test_complete_reader_sets_conservative_time_without_faking_other_observations(self):
        self.snapshots()
        self.assertTrue(finish_observation(self.root,None,1999.8,2040))
        raw=self.load('state/shop/evidence_raw.json')
        self.assertEqual(raw['ledger_observed_at'],2000)
        self.assertEqual(raw['raw'],self.raw['raw'])
        self.assertEqual(self.load('state/shop/evidence.json'),self.e)
        self.assertLess(raw['ledger_observed_at'],2040)

    def test_cached_partial_failed_mismatched_and_future_reads_cannot_gain_timestamp(self):
        cases=[]
        r=deepcopy(self.raw);r['reconciliation']['ledger_complete']=False;cases.append((self.e,r,1999.8))
        e=deepcopy(self.e);e['errors']=['ledger failed'];cases.append((e,self.raw,1999.8))
        e=deepcopy(self.e);e['observed_at']=1999;cases.append((e,self.raw,1999.8))
        cases.extend([(self.e,self.raw,2010),(self.e,self.raw,1900)])
        for e,r,start in cases:
            with self.subTest(start=start,e=e,r=r):
                self.snapshots(e,r)
                self.assertFalse(finish_observation(self.root,None,start,1950 if start==1900 else 2040))
                self.assertNotIn('ledger_observed_at',self.load('state/shop/evidence_raw.json'))
        r=deepcopy(self.raw);r['ledger_observed_at']=1000;self.snapshots(raw=r)
        finish_observation(self.root,None,1999.8,2040)
        self.assertEqual(self.load('state/shop/evidence_raw.json')['ledger_observed_at'],1000)

    def evaluated(self):
        before=deepcopy(self.e)
        before['catalog']['eggs']={'kind':'goods','unit_cost_credits':10000,
            'expected_net_profit_credits':3000,'shelf_seconds':None,
            'estimate_basis':{'quote':'q1','quote_observed_at':1980,'grade':'B',
                              'all_in_cost':10000,'sale_seq':1,'reference_price':15000}}
        self.write('.local/shop-flow.json',{'calls':[], 'evaluation':
                   {'at':1990,'quote':'q1','result':{'status':'evaluated'}}})
        return before

    def test_evaluation_survives_refresh_but_only_for_same_unexpired_quote_and_terms(self):
        before=self.evaluated();self.snapshots()
        finish_observation(self.root,before,1999.8,2040)
        result=self.load('state/shop/evidence.json')
        self.assertEqual(result['catalog']['eggs'],before['catalog']['eggs'])
        self.assertEqual(result['observed_at'],2000)
        # Each changed dependency must force evaluation again, without preserving old authority.
        for change in ('expired','quote','cost','grade','sale','fees','gas','missing_evaluation'):
            with self.subTest(change=change):
                before=self.evaluated();e=deepcopy(self.e);r=deepcopy(self.raw);q=deepcopy(self.quote)
                if change=='expired':q['observed_at']=1800
                if change=='quote':q['response']['quote']='q2'
                if change=='cost':q['response']['total']=12000
                if change=='grade':q['response']['units'][0]['grade']=None
                if change=='sale':r['raw']['ledger']=[]
                if change=='fees':e['fees']['seller_bps']=200
                if change=='gas':e['money']['gas_reserve_wei']=200
                if change=='missing_evaluation':self.write('.local/shop-flow.json',{})
                self.write('state/shop/supply_quote.json',q);self.snapshots(e,r)
                finish_observation(self.root,before,1999.8,2040)
                self.assertEqual(self.load('state/shop/evidence.json')['catalog'],{})

    def test_turnover_estimate_survives_only_while_verified_cost_profile_matches(self):
        before=self.evaluated()
        before['catalog']['eggs']['estimate_basis'].update(pricing_profile='turnover-v1',gas_reserve_credits=1)
        normalized=dict(self.e,validation_batch={'enabled':True})
        self.snapshots()
        with patch('strategy.runtime.read_evidence',return_value=normalized):
            finish_observation(self.root,before,1999.8,2040)
        self.assertEqual(self.load('state/shop/evidence.json')['catalog']['eggs'],before['catalog']['eggs'])
        for invalid in (None,dict(self.e,validation_batch={'enabled':False}),
                        dict(normalized,money={'gas_reserve_wei':2000,'credit_wei':1000})):
            self.snapshots()
            with patch('strategy.runtime.read_evidence',return_value=invalid):
                finish_observation(self.root,before,1999.8,2040)
            self.assertEqual(self.load('state/shop/evidence.json')['catalog'],{})

    def test_transient_rejection_refreshes_and_retries_same_quote_without_sku_cooldown(self):
        with patch('shop_flow.time.time',return_value=2000):
            self.flow.feedback('shop_quote_evaluate',{'ok':True,'result':{'status':'rejected','reason':'stale_snapshot'}})
        c=context(2000);c['purchase_handoff']['quote']={'sku':'eggs','qty':1,
            'response':{'quote':'q1','units':[{'grade':'B','kind':'goods'}]},'remaining_seconds':100,'evaluation_quote':None}
        state=self.flow.state(2000)
        self.assertNotIn('eggs',state.get('rejections',{}))
        self.assertEqual(self.flow.plan(c,self.prep,state,2001)['action'],'shop_evidence')
        self.write('state/shop/evidence_raw.json',{'observed_at':2002,'ledger_observed_at':2002})
        self.assertEqual(self.flow.plan(c,self.prep,state,2003)['action'],'shop_quote_evaluate')
        with patch('shop_flow.time.time',return_value=2004):
            self.flow.feedback('shop_quote_evaluate',{'ok':True,'result':{'status':'rejected','reason':'stale_snapshot'}})
        self.assertIn('wait',self.flow.plan(c,self.prep,self.flow.state(2004),2004),'bounded retry per quote')
        c['purchase_handoff']['quote']['remaining_seconds']=2
        self.assertIn('wait',self.flow.plan(c,self.prep,state,2004),'never extend quote expiry')

    def test_legacy_transient_cooldown_is_ignored_but_real_rejections_remain(self):
        state={'calls':[], 'quotes':[], 'rejections':
               {'eggs':{'at':1990,'reason':'stale_snapshot'},'rice':{'at':1990,'reason':'no_same_grade_public_sale'}}}
        self.assertEqual(self.flow.plan(context(2000),self.prep,state,2000)['args'],{'sku':'eggs'})
        self.assertEqual(state['rejections']['eggs']['reason'],'stale_snapshot','history preserved')
        state['rejections']['eggs']['reason']='nonpositive_profit'
        self.assertIn('wait',self.flow.plan(context(2000),self.prep,state,2000))

    def test_direct_demand_estimate_survives_refresh_only_while_original_plan_is_valid(self):
        before=self.evaluated();basis=before['catalog']['eggs']['estimate_basis']
        basis.update(source='repeated_direct_demand',plan_id='plan',sale_seq=None)
        inputs=[{'id':str(i),'conversation':str(i),'origin':'received_a2a','at':1950,
                 'text':'eggs please','source':'https://fixture.invalid','candidates':[{'sku':'eggs','list_price':20000}]} for i in (1,2)]
        target={'sku':'eggs','qty':1,'max_total_credits':12000,'reason':'repeat requests',
                'pricing':{'expected_sale_price':15000,'basis':'repeat demand'},
                'sources':[{'id':r['id'],'excerpt':'eggs'} for r in inputs]}
        plan={'schema':1,'id':'plan','at':1970,'expires':9170,'baseline_spent':0,'budget':150000,
              'targets':[target],'inputs':inputs}
        self.write('.local/buy-plan.json',plan)
        raw=deepcopy(self.raw);raw['raw']['ledger']=[];self.snapshots(raw=raw)
        finish_observation(self.root,before,1999.8,2040)
        self.assertEqual(self.load('state/shop/evidence.json')['catalog']['eggs'],before['catalog']['eggs'])
        plan['inputs'][1]['origin']='forum';self.write('.local/buy-plan.json',plan);self.snapshots(raw=raw)
        finish_observation(self.root,before,1999.8,2040)
        self.assertEqual(self.load('state/shop/evidence.json')['catalog'],{})

    def test_actual_role_reader_path_normalizes_only_verified_successful_reads(self):
        shared=SimpleNamespace(root=self.root,execution_lock=threading.RLock(),
            tools={'shop_evidence':{'perm':{'identity':['shop'],'wallet':[],'write':[]}}},
            evidence_guard=SimpleNamespace(installed=lambda t:{'passed':True}),
            safety=SimpleNamespace(gate=lambda *a:None),repair_budget=SimpleNamespace(observed=lambda n:None))
        def run(*a):self.snapshots();return {'ok':True,'result':{'status':'complete'}}
        shared.call=Mock(side_effect=run);box=RoleToolbox(shared,'inventory')
        with patch.object(box,'reader_ready',return_value=True), \
             patch('role_runtime.role_context',return_value='{}'),patch('role_runtime.time.time',return_value=2000):
            box.call('shop_evidence',{})
        self.assertEqual(self.load('state/shop/evidence_raw.json')['ledger_observed_at'],2000)
        for verified,success in ((False,True),(True,False)):
            shared.call=Mock(side_effect=lambda *a:(self.snapshots() or {'ok':success}))
            with patch.object(box,'reader_ready',return_value=verified), \
                 patch('role_runtime.role_context',return_value='{}'),patch('role_runtime.time.time',return_value=2000):
                box.call('shop_evidence',{})
            self.assertNotIn('ledger_observed_at',self.load('state/shop/evidence_raw.json'))


if __name__=='__main__':unittest.main()
