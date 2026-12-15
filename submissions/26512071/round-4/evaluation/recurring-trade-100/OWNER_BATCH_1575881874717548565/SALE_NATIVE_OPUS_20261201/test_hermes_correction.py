"""Independent correction acceptance. Preserve author tests; adapt only intended signer factory composition."""
import sys,json,copy,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_sale_native as original
sn=original.sn

class CorrectedComposition(original.NativeSale):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.signer.http.shutdown(); cls.signer.http.server_close()
        cls.signer_clock=cls.clock
        cls.signer=sn.guarded_signer_class(original.agent_kit.Signer,clock=lambda:cls.signer_clock)({'shop':cls.wallet},cls.root)
    def setUp(self):
        super().setUp(); type(self).signer_clock=self.clock
    def test_6_exact_signer_negatives(self):
        g=sn.gate(self.root,{'units':[original.real_unit()]},{original.SKU:original.UNIT},{'task_id':'direct-test-001','data':{'sku':original.SKU}},original.SHOP,self.clock)
        permit=sn.Permit(g,original.SHOP,'https://fixture.invalid')
        q={'id':original.SHOP,'shop':original.SHOP,'item':g['sku'],'price':g['price'],'task':g['task'],'currency':'credits','unit':g['unit'],'claim':g['grade'],'warranty_hours':0,'private':True,'shop_url':'https://fixture.invalid','iat':int(self.clock),'cert':g['cert']}
        cases=[('arbitraryJWT',{'arbitrary':'not-checkout'},False),('correct_held_sameSKU',dict(q,unit='u-held-unreleased'),False),('TTLexpired',q,True),('wrong_shopURL',dict(q,shop_url='https://attacker.invalid'),False)]
        for label,payload,expired in cases:
            self.assertIsInstance(self.signer.open_scope(permit),str)
            cap=self.signer.grant(sn.TOOL,{'wallet':['sign_jwt'],'identity':['shop']},10)
            self.signer.close_scope()
            if expired: type(self).signer_clock=g['deadline']+1
            before=len(self.signer.obligations)
            try:
                with self.assertRaisesRegex(PermissionError,'sale_guard:'):
                    self.signer.do({'cap':cap,'op':'sign_jwt','role':'shop','payload':payload})
                self.assertEqual(len(self.signer.obligations),before)
                print('EXACT_SIGNER_NEGATIVE',label,'REJECTED; zero underlying signatures')
            finally:
                self.signer.revoke(cap); type(self).signer_clock=self.clock

if __name__=='__main__': unittest.main(verbosity=2)
