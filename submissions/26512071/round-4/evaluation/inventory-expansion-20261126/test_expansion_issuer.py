"""Param-only extension check for owner message 1575344517656088787: the INSTALLED generic_sku_checkout (generic8,
executed unchanged via the existing market-pricing harness) issues for the exact two new food SKUs given only new
registry entries + new empty journals. Temp cwd, ephemeral eth_account key, fixture HTTP; no live effects.
Strict active policy: a new SKU without an accepted snapshot entry stays unpriced (zero sign)."""
import copy
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'evaluation', 'market-pricing-claude'))
import test_price_checkout as PC      # noqa: E402
import test_price_consumers as C      # noqa: E402

GEN_SHA = '3f20f986172550245477499b1b270117efb6103c1b2cacfa86781d6d301d8579'
TARGETS = {'Gee21123c': ('[호랑이김치]국산100%전라도 포기 배추김치2kg', 13210, 'jx_gee21123c_test_journal_01'),
           'Gfb75cab6': ('[하남돼지집]국내산 양념 돼지갈비 포갈비500g', 9900, 'jx_gfb75cab6_test_journal_01')}


class Expansion(PC.Generic):
    def setUp(self):
        super().setUp()
        self.assertEqual(PC.ps.sha_file(PC.GEN), GEN_SHA)
        tissue = [u for u in self.inv['units'] if u['unit'] == PC.TISSUE_UNIT][0]
        self.exp = float(int(time.time()) + 3 * 86400)
        for i, (sku, (name, price, jid)) in enumerate(TARGETS.items()):
            u = copy.deepcopy(tissue)
            c = dict(tissue['cert']['cert'], sku=sku, unit='u-new%d' % i, kind='food', grade='B',
                     expires_at=int(self.exp))
            u.update(sku=sku, unit='u-new%d' % i, name=name, list_price=price, kind='food', grade='A',
                     expires_at=self.exp, cert=dict(tissue['cert'], cert=c))
            self.inv['units'].append(u)
        self.register()

    def register(self, **over):
        p = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
        with open(p) as f:
            a = json.load(f)
        for sku, (_, price, jid) in TARGETS.items():
            a['checkout_registry'][sku] = dict(dict(tool='generic_sku_checkout', logic_sha256=GEN_SHA,
                                                    price_credits=price, journal_id=jid, kind='food'), **over)
            with open('demand_checkout_records/%s.json' % sku, 'w') as f:
                json.dump({'schema': 'demand-checkout-journal-v1', 'sku': sku, 'journal_id': jid,
                           'reservations': {}}, f)
        with open(p, 'w') as f:
            json.dump(a, f)

    def sell_sku(self, sku, task, **data):
        kit = PC.Kit()
        return self.gen.run({'task_id': task, 'data': dict({'sku': sku, 'qty': 1}, **data)}, kit), kit.signed

    def test_staging_issues_food_at_catalogue_with_current_grade(self):
        self.good()
        self.activate(accepted=False)
        for i, (sku, (_, price, _)) in enumerate(TARGETS.items()):
            out, signed = self.sell_sku(sku, 't-' + sku)
            self.assertEqual(out.get('state'), 'completed', out)
            p = signed[0]
            self.assertEqual((p['item'], p['price'], p['unit'], p['claim']), (sku, price, 'u-new%d' % i, 'A'))
            self.assertEqual(self.sell_sku(sku, 't-' + sku), (out, []))          # same-task retry, no re-sign
            self.assertEqual(self.sell_sku(sku, 't2-' + sku)[1], [])             # unit reserved

    def test_active_without_snapshot_entry_is_hidden(self):
        self.good()
        self.activate()
        for sku in TARGETS:
            out, signed = self.sell_sku(sku, 'a-' + sku)
            self.assertEqual(signed, [], out)
        out, signed = self.sell_sku(C.TI, 'tissue')                             # existing SKU unaffected
        self.assertEqual((out.get('state'), signed[0]['price']), ('completed', 9692), out)

    def test_wrong_kind_missing_journal_and_expiry_window_sign_nothing(self):
        self.good()
        self.activate(accepted=False)
        self.register(kind='goods')
        for sku in TARGETS:
            self.assertEqual(self.sell_sku(sku, 'k-' + sku)[1], [])
        self.register()
        os.unlink('demand_checkout_records/Gee21123c.json')
        self.assertEqual(self.sell_sku('Gee21123c', 'j')[1], [])
        self.assertEqual(self.sell_sku('Gfb75cab6', 'w', use_within_hours=24 * 30)[1], [])
        self.register(price_credits=0)
        self.assertEqual(self.sell_sku('Gfb75cab6', 'z')[1], [])


if __name__ == '__main__':
    unittest.main()
