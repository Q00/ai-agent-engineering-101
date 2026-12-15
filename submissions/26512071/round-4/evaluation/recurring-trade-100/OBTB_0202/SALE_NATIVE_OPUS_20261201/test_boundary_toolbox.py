"""BOUNDARY_FIX via the ACTUAL SDK Toolbox -> forge_runner subprocess -> HTTP Signer worker thread, immutable native
generic_sku_checkout, local fake Market only (inherits the original sandbox: ephemeral wallet, temp root byte-copies).
HISTORICAL FIXTURE clock only (proposal9692 expired); nothing live."""
import json, shutil, threading, unittest
import test_sale_native as original
sn, URL = original.sn, 'https://fixture.invalid'
JOURNAL = 'demand_checkout_records/Ge7c7a1f6.json'


class ToolboxBoundary(original.NativeSale):
    test_0_real_cert_crypto_and_anchor = test_1_positive_then_identical_retry = None   # run in the original suite
    test_2_neg_held_same_sku_outside_release = test_3_neg_arbitrary_jwt_on_allowed_tool = None
    test_4_neg_expired_native_price_ttl = test_5_other_held_units_blocked = None

    def setUp(self):
        super().setUp()
        shutil.copyfile(original.ROOT / JOURNAL, self.root / JOURNAL)    # temp root only: pristine native journal

    def gate(self, task):
        return sn.gate(self.root, {'units': self.market.units}, {original.SKU: original.UNIT},
                       {'task_id': task, 'data': {'sku': original.SKU}}, original.SHOP, self.clock)

    def test_7_toolbox_wrong_shop_url_zero_sign(self):
        g, n0, r0 = self.gate('tb-task-0007'), len(self.signer.obligations), len(self.signer.refusals)
        tb = self.toolbox(); tb.ctx['shop_url'] = 'https://attacker.invalid'
        self.signer.open_scope(sn.Permit(g, original.SHOP, URL))
        try:
            out = self.run_tool(lambda: tb.call(sn.TOOL, {'task_id': 'tb-task-0007', 'data': {'sku': original.SKU}}), self.clock)
        finally:
            self.signer.close_scope()
        print('\nTOOLBOX_WRONG_SHOP_URL', json.dumps(out)[:300])
        self.assertNotEqual((out.get('result') or {}).get('state'), 'completed')
        self.assertEqual(self.signer.refusals[r0:], ['payload_terms'])          # native masks it as checkout_failed
        self.assertEqual(self.signs, []); self.assertEqual(len(self.signer.obligations), n0)

    def test_8_toolbox_foreign_concurrent_call_cannot_use_owner_permit(self):
        g, n0, r0 = self.gate('tb-owner-0008'), len(self.signer.obligations), len(self.signer.refusals)
        opened, fdone, res = threading.Event(), threading.Event(), {}

        def owner():
            self.signer.open_scope(sn.Permit(g, original.SHOP, URL)); opened.set(); fdone.wait(120)
            try:
                res['fsigns'], res['frefusals'] = list(self.signs), self.signer.refusals[r0:]
                shutil.copyfile(original.ROOT / JOURNAL, self.root / JOURNAL)   # foreign RESERVED row is temp-only
                res['owner'] = self.run_tool(lambda: self.toolbox().call(sn.TOOL, {'task_id': 'tb-owner-0008',
                                                                                  'data': {'sku': original.SKU}}), self.clock)
            finally:
                self.signer.close_scope()

        def foreign():
            opened.wait(60)
            try:
                res['foreign'] = self.run_tool(lambda: self.toolbox().call(sn.TOOL, {'task_id': 'tb-foreign-0008',
                                                                                    'data': {'sku': original.SKU}}), self.clock)
            finally:
                fdone.set()
        ts = [threading.Thread(target=owner), threading.Thread(target=foreign)]
        [t.start() for t in ts]; [t.join(180) for t in ts]
        print('\nTOOLBOX_FOREIGN', json.dumps(res.get('foreign'))[:300])
        self.assertEqual(res['frefusals'], ['no_owned_scope'])
        self.assertNotEqual(res['foreign']['result']['state'], 'completed')
        self.assertEqual(res['fsigns'], [])
        r = res['owner']['result']
        self.assertEqual(r['state'], 'completed')
        v = sn.post_verify(r['data']['checkout_jwt'], self.wallet.address, g, original.SHOP)
        self.assertEqual((v['unit'], v['price']), (original.UNIT, 9692))
        self.assertEqual(self.signs, ['sign_jwt'])
        self.assertEqual([(o['task'], o['shop_url']) for o in self.signer.obligations[n0:]], [('tb-owner-0008', URL)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
