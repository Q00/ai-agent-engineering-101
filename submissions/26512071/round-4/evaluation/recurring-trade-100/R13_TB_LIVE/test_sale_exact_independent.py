"""Independent acceptance negatives; no live capabilities/network."""
import sys
import unittest
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import test_sell_phase as author

class IndependentSignerBinding(author.MaintenanceComposition):
    # Run only these independent cases, not inherited author cases.
    def test_reject_arbitrary_payload_with_allowed_tool(self):
        cap=self.signer.grant(author.sp.SALE_TOOL,{'wallet':['sign_jwt'],'identity':['shop']},60)
        self.enable()
        with self.assertRaises(author.hm.MaintenanceClosed):
            self.signer.do({'cap':cap,'op':'sign_jwt','role':'shop','payload':{'sub':'unbound-arbitrary-payload'}})

    def test_reject_held_same_sku_at_actual_signer(self):
        cap=self.signer.grant(author.sp.SALE_TOOL,{'wallet':['sign_jwt'],'identity':['shop']},60)
        self.enable()
        sku=next(iter(self.adm))
        with self.assertRaises(author.hm.MaintenanceClosed):
            self.signer.do({'cap':cap,'op':'sign_jwt','role':'shop',
                            'payload':{'item':{'sku':sku,'unit':'u-held00000001'},'price':self.adm[sku]['price']}})

class IndependentPriceTTL(unittest.TestCase):
    def test_gate_closes_when_native_price_expires(self):
        g=author.sp.SaleGate({'Gabc12345':{'unit':'u-fixture','price':1,'price_ttl_expires_at':10}},100,clock=lambda:11)
        self.assertFalse(g.active(),'SaleGate must not outlive the native market-AI price TTL')

if __name__=='__main__':
    suite=unittest.TestSuite([IndependentSignerBinding('test_reject_arbitrary_payload_with_allowed_tool'),
                             IndependentSignerBinding('test_reject_held_same_sku_at_actual_signer'),
                             IndependentPriceTTL('test_gate_closes_when_native_price_expires')])
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(not result.wasSuccessful())
