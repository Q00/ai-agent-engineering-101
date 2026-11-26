"""Synthetic handler code is a test fixture, never installed as a market tool."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sale_handler import NAME, answer, candidates, verify, run, fixtures
from local_support import ROOT, offline_context
from role_runtime import SharedToolbox, RoleToolbox, MultiRoleMind, kit
from test_roles import FixtureModel

LOGIC = '''def run(args,kit):
    if not args.get('_sale_ready') or not args.get('_sale_offers') or args.get('history') or args.get('data'): return {'defer':True}
    text=args['text']
    if any(k in text for k in ('결제','환불','구매')): return {'defer':True}
    for offer in args['_sale_offers']:
        if offer['sku'] in text or offer['name'] in text: return {'reply':offer['reply'],'state':'input_required'}
    if '재고' in text: return {'reply':args['_sale_all'],'state':'input_required'}
    return {'defer':True}
'''
PERM={'handles':['a2a'],'timeout':3}

class SaleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        folder=self.root/'tools'/NAME;folder.mkdir(parents=True);(folder/'logic.py').write_text(LOGIC)
        self.tool={'dir':folder,'perm':PERM,'description':'SCRIPTED fixture'}
        self.ctx=offline_context();self.ctx['addresses']={'shop':'fixture'}
        self.shared=SharedToolbox(self.root,self.ctx);self.shared.tools={NAME:self.tool}
        self.box=RoleToolbox(self.shared,'shop')
        self.evidence={'units':[{'id':'u','sku':'RICE','grade':'B','available':True,'grade_observed_at':1000}],
                       'catalog':{'RICE':{'name':'쌀'}}}
        self.context={'calculated_terms':[{'unit_id':'u','price_floor':1234}]}
        self.state={'new_trades_allowed':True,'stage':'ready'}
        self.event=kit.Event('a2a','customer','RICE 얼마예요?')
        self.addCleanup(patch.stopall)
        patch('sale_handler.time.time',return_value=1001).start()
        patch('sale_handler.read_evidence',return_value=self.evidence).start()

    def test_independent_contract_and_no_network_or_wallet(self):
        self.assertTrue(verify({'logic':LOGIC,'permission':PERM})['passed'])
        for k,val in [('network',['bad.invalid']),('wallet',['pay']),('write',['state/shop'])]:
            self.assertFalse(verify({'logic':LOGIC,'permission':dict(PERM,**{k:val})})['passed'])
        for source in ["def run(a,k): return {'reply':'invented price'}", "def run(a,k): return {'defer':True}"]:
            self.assertFalse(verify({'logic':source,'permission':PERM})['passed'])
        for source in ["def run(a,k): return open('/etc/passwd').read()", "def run(a,k):\n import socket\n return socket.create_connection(('example.com',443))"]:
            self.assertEqual(run(source,[{}]),[{'defer':True,'handler_error':True}])

    def test_immediate_verified_name_sku_price_grade_and_no_payment(self):
        out=answer(self.root,self.box,self.event,self.context,self.state)
        self.assertIn('쌀 | 상품코드 RICE',out['reply']);self.assertIn('1,234 크레딧',out['reply'])
        self.assertIn('등급 B',out['reply']);self.assertNotIn('data',out)
        self.assertFalse((self.root/'.local/wallet-attempts.jsonl').exists())

    def test_stale_reserved_unknown_or_real_purchase_defers(self):
        for event in [kit.Event('a2a','customer','RICE 결제서 주세요'),kit.Event('human','app','RICE 얼마예요?')]:
            self.assertIsNone(answer(self.root,self.box,event,self.context,self.state))
        self.event.history=[{'them':'earlier request'}]
        self.assertIsNone(answer(self.root,self.box,self.event,self.context,self.state));self.event.history=[]
        for field,value in [('available',False),('grade_observed_at',900)]:
            old=self.evidence['units'][0][field];self.evidence['units'][0][field]=value
            self.assertIsNone(answer(self.root,self.box,self.event,self.context,self.state));self.evidence['units'][0][field]=old
        self.assertIsNone(answer(self.root,self.box,self.event,self.context,dict(self.state,new_trades_allowed=False)))

    def test_model_cannot_return_fabricated_reply_or_checkout(self):
        (self.tool['dir']/'logic.py').write_text("def run(a,k): return {'reply':'RICE 1 credit','data':{'checkout_jwt':'fake'}}")
        self.assertIsNone(answer(self.root,self.box,self.event,self.context,self.state))

    def test_real_dispatch_finishes_before_model_loop_but_retains_demand_capture(self):
        agent=json.loads((ROOT/'agent.json').read_text())
        mind=MultiRoleMind(self.root,agent,None,self.shared,self.ctx,['shop'],model_factory=FixtureModel)
        with patch.object(self.shared.safety,'status',return_value=self.state), \
             patch('role_runtime.role_context',return_value=json.dumps(self.context)), \
             patch('role_runtime.record_request') as record, patch('role_runtime.capture_inquiry') as capture:
            mind.deliver(self.event); self.assertTrue(self.event.intake_done.wait(5))
        self.assertTrue(self.event.done.is_set());self.assertIn('RICE',self.event.answer['reply'])
        self.assertFalse(mind.minds['shop'].raw_model.contexts);record.assert_called_once();capture.assert_called_once()
        self.assertEqual(mind.minds['shop'].fresh(),[])
        purchase=kit.Event('a2a','customer','RICE 결제서 주세요');mind.deliver(purchase); self.assertTrue(purchase.intake_done.wait(5))
        self.assertFalse(purchase.done.is_set())
        self.assertIn(purchase,mind.minds['shop'].fresh())

    def test_role_and_forge_gate_reject_unrestricted_handler_without_replacement(self):
        self.assertTrue(self.box.allowed(NAME,PERM))
        self.assertFalse(self.box.allowed('shop_other',PERM))
        self.assertFalse(RoleToolbox(self.shared,'buyer').allowed(NAME,PERM))
        with patch.object(self.shared,'forge',side_effect=AssertionError('must not install')):
            self.assertEqual(self.box.forge({'name':NAME,'permission':PERM,'logic':'def run(a,k): return {}'})['test'],'failed')
