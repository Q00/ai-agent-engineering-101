"""Actual model-authored evaluator goes through ordinary forge and independent cases."""
import hashlib,json,tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from customer_repairs import apply
from evaluator_contract import verify
from local_support import ROOT,offline_context,load_kit
from role_runtime import SharedToolbox

class InventoryRepairTests(unittest.TestCase):
    def test_actual_model_proposal_passes_contract_and_normal_forge(self):
        proposal=json.loads((ROOT/'strategy/inventory_repairs.json').read_text())[0]
        self.assertTrue(verify(proposal['args'])['passed'])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'logs').mkdir();folder=root/'tools/shop_quote_evaluate';folder.mkdir(parents=True)
            contents={'logic.py':'def run(args,kit): return {}\n','test.py':'def test(run,kit): pass\n',
                'permission.yml':load_kit().write_permission('shop_quote_evaluate','synthetic old evaluator',proposal['args']['permission'],1,None)}
            for n,v in contents.items():(folder/n).write_text(v)
            hashes={n:hashlib.sha256((folder/n).read_bytes()).hexdigest() for n in contents}
            (folder/'forge.json').write_text(json.dumps({'version':1,'sha256':hashes}));proposal['expected_sha256']=hashes
            bundle=root/'proposal.json';bundle.write_text(json.dumps([proposal]))
            shared=SharedToolbox(root,offline_context())
            with patch.object(shared,'call',side_effect=AssertionError('No market execution on install')):
                out=apply(shared,bundle)
            self.assertEqual(out[0]['status'],'passed',out)
            self.assertEqual(apply(shared,bundle)[0]['status'],'already_applied')
            self.assertTrue((root/'tools/.deprecated/shop_quote_evaluate@1/logic.py').exists())

if __name__=='__main__':unittest.main()
