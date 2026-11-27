"""Slow reads must not hold the sales lock or overwrite changed payment state."""
import hashlib,json,threading,tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import unittest
from background_observation import refresh
from local_support import offline_context,load_kit
from role_runtime import SharedToolbox
from test_evidence_guard import LOGIC,PERM
import test_analyst


class BackgroundTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        ctx=offline_context();ctx['tokens']={'shop':'synthetic'}
        self.shared=SharedToolbox(self.root,ctx);f=self.root/'tools/shop_evidence';f.mkdir()
        contents={'logic.py':LOGIC,'test.py':'def test(run,kit): pass',
                  'permission.yml':'name: shop_evidence\npermission:\n'+''.join('  '+k+': '+json.dumps(v)+'\n' for k,v in PERM.items())}
        for n,v in contents.items():(f/n).write_text(v)
        (f/'forge.json').write_text(json.dumps({'sha256':{n:hashlib.sha256((f/n).read_bytes()).hexdigest() for n in contents}}))
        self.shared.load();self.d=self.root/'state/shop';self.d.mkdir(parents=True)
        (self.d/'purchases.json').write_text('{}');(self.d/'evidence.json').write_text('{"observed_at":100}')
        self.enter=threading.Event();self.resume=threading.Event()

    def run_case(self,mutate=False):
        result=[];kit=load_kit()
        def slow(box,name,mode,args):
            self.assertNotEqual(box.root,self.root)
            self.assertIsNone(box.ctx['signer'].grant(name,{'wallet':[]},30))
            self.enter.set();self.assertTrue(self.resume.wait(3))
            d=box.root/'state/shop'
            (d/'evidence_raw.json').write_text(json.dumps({'observed_at':200,'raw':{'ledger':[]},'reconciliation':{'ledger_complete':True}}))
            (d/'evidence.json').write_text(json.dumps({'observed_at':200,'errors':[],'catalog':{}}))
            return {'ok':True,'result':{'status':'complete'}}
        with patch('observation_refresh.verified_reader',return_value=True),patch.object(kit.Toolbox,'run',slow),patch('background_observation.time.time',return_value=200):
            worker=threading.Thread(target=lambda:result.append(refresh(self.shared)));worker.start()
            try:
                self.assertTrue(self.enter.wait(3))
                self.assertTrue(self.shared.execution_lock.acquire(timeout=.2),'customer/payments must not wait for HTTP')
                try:
                    if mutate:(self.d/'purchases.json').write_text('{"payment":"new immutable receipt"}')
                    self.assertEqual(json.loads((self.d/'evidence.json').read_text())['observed_at'],100)
                finally:self.shared.execution_lock.release()
            finally:self.resume.set();worker.join(3)
        self.assertFalse(worker.is_alive());return result[0]

    def test_slow_read_is_concurrent_but_commit_is_atomic_for_consumers(self):
        self.assertTrue(self.run_case()['ok'])
        self.assertEqual(json.loads((self.d/'evidence_raw.json').read_text())['ledger_observed_at'],200)

    def test_payment_changes_discard_background_snapshot_without_overwrite(self):
        self.assertEqual(self.run_case(True)['error'],'observation_conflict_retry')
        self.assertEqual(json.loads((self.d/'evidence.json').read_text())['observed_at'],100)
        self.assertIn('new immutable receipt',(self.d/'purchases.json').read_text())

    def test_inventory_pending_is_not_shop_pending(self):
        setup=test_analyst.AnalystTests();setup.setUp();self.addCleanup(setup.doCleanups)
        shop=setup.owner.minds['shop'];inventory=setup.owner.minds['inventory']
        shop.pending['customer']=SimpleNamespace(done=threading.Event())
        self.assertTrue(shop.model.has_pending())
        self.assertFalse(inventory.model.has_pending())
        self.assertIsNot(shop.raw_model,inventory.raw_model)

if __name__=='__main__':unittest.main()
