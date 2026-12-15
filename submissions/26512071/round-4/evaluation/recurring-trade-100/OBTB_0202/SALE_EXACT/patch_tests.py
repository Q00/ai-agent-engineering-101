"""One-shot test patch: positive fixtures target only SKUs with exact acquisition facts; add D3 SDK checkout."""
from pathlib import Path

p = Path(__file__).resolve().parents[1] / 'test_sell_phase.py'
s = p.read_text(encoding='utf-8')


def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (a[:70], s.count(a))
    s = s.replace(a, b)


rep("        cls.skus = sorted(prices)\n", "        cls.skus = sorted(prices)\n"
    "        cls.fact = [k for k in cls.skus if sp.exact_cost_credits(cls.bounds['skus'][k]) is not None]\n"
    "        assert cls.fact, 'no SKU with exact acquisition facts'\n")
s = s.replace("s = self.skus[0]", "s = self.fact[0]")
rep("""        self.assertEqual({k: v['price'] for k, v in r['admitted'].items()}, self.prices)
""", """        self.assertEqual({k: v['price'] for k, v in r['admitted'].items()}, {k: self.prices[k] for k in self.fact})
        for k in set(self.skus) - set(self.fact):   # e.g. Ge7c7a1f6: registry has no exact acquisition facts
            self.assertEqual(r['refused'][k], 'no_exact_acquisition_facts')
""")
rep("        a = self.approval(issued_at=later, expires_at=later + 60)\n",
    "        a = self.approval(issued_at=later, expires_at=later + 60, skus=list(self.fact))\n")
rep("        self.assertEqual(r['admitted'], {})\n        self.assertEqual(set(r['refused'].values()), {'cert_signature'})",
    "        self.assertEqual(r['admitted'], {})\n        self.assertEqual({r['refused'][k] for k in self.fact}, {'cert_signature'})\n"
    "        self.assertNotIn('Gfb75cab6', r['admitted'])\n        self.assertNotIn('Ge7c7a1f6', r['admitted'])")
rep("self.post({'method': 'message/send', 'params': {'sku': self.skus[0]}})",
    "self.post({'method': 'message/send', 'params': {'sku': self.fact[0]}})")
rep("\nif __name__ == '__main__':", '''
import checkout_closure as cc  # noqa: E402
import test_checkout_closure as tcc  # noqa: E402

D3_EVIDENCE = {}


class SdkCheckoutComposed(tcc.Base):
    """D3: ACTUAL SDK checkout (real forge_runner guard + agent_kit.Signer ephemeral wallet + worker_shim FakeRPC
    inventory) after a REAL owner_batch purchase loop in a scratch root, composed with the REAL installed
    hold_maintenance + sale phase. Price comes only from the native market-AI reader. No production key/JWT."""

    def install_maintenance(self):
        import price_snapshot
        self.orig = (agent_kit.Toolbox.__dict__['__init__'], agent_kit.Signer.__dict__['do'], agent_kit.agent_app,
                     price_snapshot.served_inventory, price_snapshot.propose)
        hm._INSTALL = None
        a = hm.make_approval(self.root)
        a['parent_accepted'] = True
        ap = self.tmp / 'hm_approval.json'
        ap.write_text(json.dumps(a), encoding='utf-8')
        r = hm.install(agent_kit, self.root, ap)
        self.assertTrue(r['installed'], r)

    def tearDown(self):
        if hm._INSTALL is not None:
            hm._rollback(hm._INSTALL)
            hm._INSTALL = None
        super().tearDown()

    def admit_unit(self, u):
        now = time.time()
        a = sp.approval_template(self.root, now)
        a.update(approved=True, parent_accepted_sell_phase=True, owner_message_id='1', skus=[u['sku']],
                 expires_at=now + 600)
        return sp.admit(self.root, a, self.snap(u), now, market_address=self.market.address)

    def test_D3_one_unit_sdk_checkout_and_held_same_sku(self):
        u, native = self.closed_loop()
        self.approve_in_copy()
        self.install_maintenance()
        r = self.admit_unit(u)
        self.assertTrue(r['active'], r)
        self.assertEqual(r['admitted'][tcc.SKU]['price'], native['price'])        # market-AI native price only
        closed = self.oneoff('task-closed', u, wd='tb0')                           # maintenance, sale phase off
        en = sp.enable_sale_phase(agent_kit, self.root, sp.SaleGate(r['admitted'], time.time() + 600))
        self.assertTrue(en['enabled'], en)
        out = self.oneoff('task-1', u, wd='tb1')
        self.assertEqual((out.get('result') or {}).get('state'), 'completed', out)
        self.assertEqual(out['payments_sent'], [])
        held = self.unit(uid='u-held0002cc')                                       # SAME SKU, not the receipt unit
        rh = self.admit_unit(held)
        self.assertEqual(rh['refused'].get(tcc.SKU), 'unit_mismatch_registry', rh)
        oh = self.oneoff('task-h', held, wd='tb2')
        self.assertEqual(oh.get('error'), 'inventory_unit_not_confirmed_receipt', oh)
        D3_EVIDENCE.update(
            native_price=native['price'], admitted=r['admitted'][tcc.SKU]['price'],
            maintenance_only_result=(closed.get('result') or closed.get('error')),
            sale_phase_result=out['result'], payments_sent=out['payments_sent'],
            held_admit=rh['refused'], held_checkout=oh.get('error'))
        out_path = Path(__file__).resolve().parent / 'SALE_EXACT' / 'd3_sdk_checkout_evidence.json'
        out_path.write_text(json.dumps(D3_EVIDENCE, indent=1, default=str), encoding='utf-8')


if __name__ == '__main__':''')
p.write_text(s, encoding='utf-8')
print('patched')
