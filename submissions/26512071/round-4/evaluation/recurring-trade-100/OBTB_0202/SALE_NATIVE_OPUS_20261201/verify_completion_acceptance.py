"""Independent acceptance probes. Failures are retained blockers, not GREEN tests."""
import json,sys,unittest,urllib.request
from pathlib import Path
from unittest.mock import patch
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H))
import test_sale_service as base
from test_sale_service import ss,SKU,find

class Acceptance(base.SaleService):
    test_a_default_hold_without_activation=None
    test_b_positive_then_duplicate_then_departure=None
    test_c_concurrent_duplicate_orders=None
    test_d_negatives_zero_sign=None
    test_e_rollback_other_process_closes_loaded_runtime=None

    def test_missing_parent_authority_after_load_closes(self):
        self.rig()
        (self.sd/'SALE_SERVICE_ACTIVATION.json').unlink()
        self.assertFalse(self.rt.is_open(),'Runtime remains open after Parent activation disappears')

    def test_owned_source_closure_drift_after_load_closes(self):
        self.rig()
        # No source byte edits: change the authoritative observed closure as a dependency-injected drift event.
        with patch.object(ss,'source_closure_sha',return_value='0'*64):
            self.assertFalse(self.rt.is_open(),'Runtime never revalidates authority/source closure after load')

    def test_signed_obligation_removes_public_availability(self):
        self.rig()
        _,r=self.sale({'sku':SKU})
        self.assertIsNotNone(find(r,'checkout_jwt'))
        c=json.loads(urllib.request.urlopen(self.app_url+'.well-known/agent-card.json',timeout=10).read())
        self.assertEqual(c.get('products'),[],'Card still advertises already-obligated unit')

if __name__=='__main__':
    out=H/'completion_receipts/independent'
    with (out/'acceptance.stderr.txt').open('w',encoding='utf-8') as f:
        r=unittest.TextTestRunner(stream=f,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Acceptance))
    receipt={'tests':r.testsRun,'failures':len(r.failures),'errors':len(r.errors),'accepted':r.wasSuccessful(),'failure_ids':[t.id() for t,_ in r.failures]}
    (out/'acceptance.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    print(json.dumps(receipt));sys.exit(0 if r.wasSuccessful() else 1)
