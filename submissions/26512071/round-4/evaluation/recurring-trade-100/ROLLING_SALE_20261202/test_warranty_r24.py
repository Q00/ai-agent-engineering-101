"""r24 (owner chat "Yes, 6-hour warranty"): staged sale_native binds warranty_hours = 6 for goods, 0 for food, through
gate -> Permit -> real SDK HTTP signer guard -> post_verify; staged sale_service tells the customer the same.
Run inside a sibling copy of SALE_NATIVE_OPUS_20261201 (test_boundary_ownership fixtures; real SDK signer, ephemeral
wallet, fixture clock, no market). Usage: copy this file next to the staged sale_native.py and run it there."""
import json, unittest
import test_boundary_ownership as B
sn = B.sn


class Warranty(B.Boundary):
    def sign(self, g, **kw):
        self.signer.open_scope(B.permit(g))
        try:
            cap = self.grant()
        finally:
            self.signer.close_scope()
        try:
            return self.post(cap, B.payload(g, **kw))
        finally:
            self.signer.revoke(cap)

    def test_warranty_for(self):
        self.assertEqual(sn.warranty_for({'kind': 'goods'}), 6)
        self.assertEqual(sn.warranty_for({'kind': 'food'}), 0)
        self.assertEqual(sn.warranty_for({}), 0)

    def test_goods_permit_signs_6_only(self):
        g = dict(B.g_for('warranty-task-0001'), warranty_hours=6)
        self.assertIn('error', self.sign(g))                       # payload says 0 -> refused
        out = self.sign(dict(g, task='warranty-task-0002'), task='warranty-task-0002', warranty_hours=6)
        self.assertIn('result', out, out)
        q = B.maroo.jwt_payload(out['result'], self.wallet.address) if hasattr(B.maroo, 'jwt_payload') else None
        g2 = dict(g, task='warranty-task-0002')
        self.assertEqual(sn.post_verify(out['result'], self.wallet.address, g2, B.SHOP)['claim'], g['grade'])
        with self.assertRaises(sn.Refuse):
            sn.post_verify(out['result'], self.wallet.address, dict(g2, warranty_hours=0), B.SHOP)

    def test_food_or_old_permit_signs_0_only(self):
        g = B.g_for('warranty-task-0003')                           # no warranty key -> 0 (old fixtures unchanged)
        self.assertIn('error', self.sign(g, warranty_hours=6))
        self.assertIn('result', self.sign(dict(g, task='warranty-task-0004'), task='warranty-task-0004'))

    def test_gate_returns_carry_warranty(self):
        src = open(sn.__file__, encoding='utf-8').read()
        self.assertEqual(src.count("return {'warranty_hours': warranty_for(u), 'sku': sku"), 3)
        self.assertNotIn("'warranty_hours': 0, 'private': True}", src)


class ChatText(unittest.TestCase):
    def test_service_text(self):
        s = open(B.HERE / 'sale_service.py', encoding='utf-8').read()
        self.assertIn("6시간 보증(생활용품)", s)
        self.assertIn("{'goods': WARRANTY_GOODS, 'food': WARRANTY}.get(", s)
        self.assertIn('생활용품은 6시간 보증, 식품은 보증 없음). ', s)


if __name__ == '__main__':
    unittest.main(verbosity=2)
