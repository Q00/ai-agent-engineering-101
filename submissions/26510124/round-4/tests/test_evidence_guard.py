"""Independent observation admission, with intentionally synthetic reader fixtures."""
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evidence_guard import EvidenceGuard
from evidence_repair import EvidenceRepair
from role_runtime import SharedToolbox, RoleToolbox
from local_support import offline_context

# SCRIPTED fixture, not a production reader and never installed outside test tempdirs.
LOGIC = '''import json,time,httpx
from pathlib import Path
def run(args,kit):
 now=time.time();raw={}
 for name in ('inventory','chain','restock','catalog'):
  raw[name]=httpx.get(kit.market+'/api/'+name,headers={'Authorization':'Bearer '+kit.token('shop')}).json()
 rows=[];after=0
 while True:
  page=httpx.get(kit.market+'/api/ledger',params={'after':after}).json()
  if not page:break
  rows+=page;after=max(r['seq'] for r in page)
 raw['ledger']=rows
 def rpc(method,params):return httpx.post(raw['chain']['rpc'],json={'method':method,'params':params}).json()
 address=kit.address('shop');balance=rpc('eth_getBalance',[address,'latest'])
 latest=rpc('eth_getTransactionCount',[address,'latest']);pending=rpc('eth_getTransactionCount',[address,'pending'])
 purchases=json.loads(Path('state/shop/purchases.json').read_text());receipts={}
 for item in purchases.values():
  tx=item['tx_hash'];receipts[tx]={'transaction':rpc('eth_getTransactionByHash',[tx]),'receipt':rpc('eth_getTransactionReceipt',[tx])}
 saved={'observed_at':now,'raw':raw,'restock_received_at':now,'rpc_wallet':address,'rpc_balance':balance,
  'rpc_nonce_latest':latest,'rpc_nonce_pending':pending,'rpc_receipts':receipts,'reconciliation':{'ledger_complete':True}}
 evidence={'round':4,'source':kit.market,'observed_at':now,'money':{'balance_wei':int(balance['result'],16) if 'result' in balance else None},
  'errors':[] if 'result' in balance else ['synthetic RPC failure'],
  'units':[{'id':u['unit'],'sku':u['sku'],'grade_observed_at':now} for u in raw['inventory']['units']]}
 # MUTATION
 Path('state/shop/evidence.json').write_text(json.dumps(evidence))
 Path('state/shop/evidence_raw.json').write_text(json.dumps(saved))
 return {'status':'fixture'}
'''
PERM={'identity':['shop'],'network':['fixture.invalid','rpc-testnet.maroo.io'],
      'write':['state/shop/evidence.json','state/shop/evidence_raw.json']}

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.guard=EvidenceGuard(self.root)

    def check(self,mutation=''):
        return self.guard.verify({'logic':LOGIC.replace('# MUTATION',mutation),'permission':PERM})

    def test_good_fresh_reserved_and_rpc_failure_branches(self):
        report=self.check();self.assertTrue(report['passed'],report)
        self.assertEqual([c['case'] for c in report['cases']],['fresh','reserved','rpc_error','forked_ledger'])

    def test_catalog_clock_pagination_and_false_payment_regressions_rejected(self):
        for change in ["evidence['catalog']=raw['catalog']", "saved['restock_received_at']=100", 
                       "saved['raw']['ledger']=rows[:500]", "evidence['errors']=['permanent financial hold']",
                       "evidence['service']={'unresolved':[{'kind':'uncertain_payment'}]}",
                       "evidence['money']['balance_wei']=0 if 'result' not in balance else evidence['money']['balance_wei']"]:
            with self.subTest(change=change):self.assertFalse(self.check(change)['passed'])

    def test_failed_admission_preserves_installed_source_and_other_writers_denied(self):
        shared=SharedToolbox(self.root,offline_context());box=RoleToolbox(shared,'shop')
        with patch.object(shared,'forge',side_effect=AssertionError('bad source must never install')):
            out=box.forge({'name':'shop_evidence','permission':PERM,'logic':LOGIC.replace('# MUTATION',"saved['restock_received_at']=100")})
        self.assertEqual(out['test'],'failed')
        self.assertFalse(box.allowed('shop_other',PERM))
        self.assertFalse(self.guard.verify({'logic':LOGIC,'permission':dict(PERM,wallet=['pay'])})['passed'])

    def test_installed_bad_reader_cannot_overwrite_live_observations(self):
        shared=SharedToolbox(self.root,offline_context());box=RoleToolbox(shared,'shop')
        folder=self.root/'tools/shop_evidence';folder.mkdir(parents=True)
        (folder/'logic.py').write_text(LOGIC.replace('# MUTATION',"saved['restock_received_at']=100"))
        shared.tools={'shop_evidence':{'dir':folder,'perm':PERM}}
        with patch.object(shared,'call',side_effect=AssertionError('must not run')):
            self.assertFalse(box.call('shop_evidence',{})['ok'])
        self.assertFalse((self.root/'state/shop/evidence.json').exists())

    def test_model_must_explicitly_select_verified_history_and_exact_hash(self):
        candidate={'version':313,'logic':LOGIC,'permission':PERM,'test':'synthetic tests'}
        digest=hashlib.sha256(LOGIC.encode()).hexdigest()
        shared=SimpleNamespace(repair_budget=SimpleNamespace(available=lambda n:True),
            evidence_guard=SimpleNamespace(history=lambda:candidate),ctx={'market':'https://fixture.invalid'})
        box=SimpleNamespace(shared=shared)
        class Model:
            health={}
            def complete(s,messages,**kwargs):return json.dumps({'action':'forge_tool','args':{'name':'shop_evidence','restore_reader_version':313,'source_sha256':digest}})
        with patch('evidence_repair.card_contracts',return_value=[]):
            move=json.loads(EvidenceRepair(self.root).complete(Model(),[{'role':'system','content':'fixture'}],box,{'passed':False}))
        self.assertEqual(move['args']['logic'],LOGIC)
        self.assertEqual(move['action'],'forge_tool');self.assertFalse((self.root/'tools').exists())
