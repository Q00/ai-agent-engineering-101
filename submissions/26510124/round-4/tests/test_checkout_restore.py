"""Exact-source recovery, historical state preservation and ordinary forge admission."""
from copy import deepcopy
import hashlib,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from checkout_restore import apply
from local_support import ROOT,offline_context,load_kit
from role_runtime import SharedToolbox


class CheckoutRestoreTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.proposal=json.loads((ROOT/'strategy/checkout_restore.json').read_text())
        folder=self.root/'tools/shop_checkout';folder.mkdir(parents=True)
        files={'logic.py':"def run(args,kit): return {'status':'rejected'}\n",
               'test.py':'def test(run,kit): assert callable(run)\n',
               'permission.yml':load_kit().write_permission('shop_checkout','synthetic broken stub',{'identity':['shop']},4,None)}
        for n,text in files.items():(folder/n).write_text(text)
        self.proposal['expected_sha256']={n:hashlib.sha256((folder/n).read_bytes()).hexdigest() for n in files}
        (folder/'forge.json').write_text(json.dumps({'sha256':self.proposal['expected_sha256'],'version':4}))
        self.bundle=self.root/'restore.json';self.bundle.write_text(json.dumps(self.proposal))
        self.shared=SharedToolbox(self.root,offline_context())
        self.shared.repair_budget.admit('shop_evidence')
        self.shared.repair_budget.installed_reader('shop_checkout')
        self.shared.repair_budget.installed_reader('shop_evidence')
        self.state=self.root/'state/shop/reservations.json';self.state.parent.mkdir(parents=True)
        self.state.write_text('{"preserve":"synthetic state sentinel"}')

    def test_restore_runs_positive_and_negative_cases_without_live_trade_and_is_idempotent(self):
        before=self.shared.repair_budget.read(time.time())
        with patch.object(self.shared,'call',side_effect=AssertionError('no live trading during restore')):
            result=apply(self.shared,self.bundle)
        self.assertEqual(result['status'],'passed',result)
        self.assertEqual(result['version'],5)
        self.assertEqual(apply(self.shared,self.bundle)['status'],'already_applied')
        self.assertEqual(self.state.read_text(),'{"preserve":"synthetic state sentinel"}')
        self.assertTrue((self.root/'tools/.deprecated/shop_checkout@4/logic.py').is_file())
        report=self.shared.safety.approval('shop_checkout',self.shared.tools['shop_checkout'])
        self.assertTrue(report['passed']);self.assertEqual(report['kind'],'checkout')
        after=self.shared.repair_budget.read(time.time())
        self.assertEqual(after['attempts'][:-1],before['attempts'])
        self.assertEqual(after['attempts'][-1]['tool'],'shop_checkout')
        self.assertEqual(after['awaiting_observation'],['shop_evidence'])

    def test_changed_source_contract_failure_and_cooldown_cannot_be_bypassed(self):
        with patch.object(self.shared.safety,'verify',return_value={'passed':False}):
            self.assertEqual(apply(self.shared,self.bundle)['status'],'contract_failed')
        self.assertIn('shop_checkout',self.shared.repair_budget.status()['awaiting_observation'])
        state=self.shared.repair_budget.read(time.time());state['retry_after']=time.time()+1000
        self.shared.repair_budget.save(state)
        self.assertEqual(apply(self.shared,self.bundle)['status'],'deferred')
        self.assertEqual(self.shared.tools['shop_checkout']['version'],4)
        self.assertEqual(self.shared.repair_budget.read(time.time())['attempts'],state['attempts'])
        (self.shared.tools['shop_checkout']['dir']/'test.py').write_text('# a different repair')
        with patch.object(self.shared.safety,'verify',side_effect=AssertionError('must preserve changed source')):
            self.assertEqual(apply(self.shared,self.bundle)['status'],'source_changed')


if __name__=='__main__':unittest.main()
