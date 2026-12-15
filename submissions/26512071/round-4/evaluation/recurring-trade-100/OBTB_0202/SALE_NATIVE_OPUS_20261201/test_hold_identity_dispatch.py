"""Official extension mode over the ACTUAL candidate install (agent_kit.Signer.do / Toolbox.__init__ / agent_app mutated in
place by candidate_hold_maintenance.install). Ephemeral temp-root fixture only; no live state."""
import json, unittest
import probe_real_hold_admission as P
from probe_real_hold_admission import S, ss, agent_kit, KEY, REF, SHOP, URL
import candidate_hold_maintenance as chm


class HoldIdentityDispatch(P.ActualHoldAdmission):
    test_actual_install_contract_before_and_after_service_load = None

    def _install(self):
        # Fixture evidence of an empty held set must be a readable ledger table,
        # not an absent database (which correctly fails closed in production).
        import sqlite3
        self.assertNotEqual(self.root.resolve(), S.sn.ROOT.resolve())
        live = sqlite3.connect((S.sn.ROOT / chm.DB_REL).as_uri() + '?mode=ro', uri=True)
        try:
            ddl = live.execute("select sql from sqlite_master where type='table' and name='batch_hold_receipts'").fetchone()[0]
        finally:
            live.close()
        db = self.root / chm.DB_REL; db.parent.mkdir(exist_ok=True)
        con = sqlite3.connect(db)
        try:
            if not con.execute("select 1 from sqlite_master where type='table' and name='batch_hold_receipts'").fetchone():
                con.execute(ddl); con.commit()
        finally:
            con.close()
        ap = self.root.parent / 'hid_approval.json'
        a = chm.make_approval(self.root); a['parent_accepted'] = True
        ap.write_text(json.dumps(a), encoding='utf-8')
        r = chm.install(agent_kit, self.root, ap); self.assertTrue(r['installed'], r)
        ctx = {'signer': self.signer, 'market': self.market.url, 'name': SHOP, 'shop_url': URL,
               'tokens': {'shop': self.token}, 'addresses': {'shop': self.wallet.address}}
        return ap, chm._INSTALL, agent_kit.Toolbox(self.root, ctx)

    def _rt(self, box, act=None):
        ss._wj(self.sd / 'SALE_SERVICE_ACTIVATION.json', act or self.activation())
        rt = ss.SaleRuntime(box, agent_kit.Toolbox, self.root, self.sd, 'fixture', clock=lambda: type(self).now,
                            shop=SHOP, authority_key=KEY, hold_ext=chm)
        REF['rt'] = rt
        return rt

    def test_identity_dispatch_and_negatives(self):
        ap, rec, rt = None, None, None
        try:
            ap, rec, box = self._install()
            guards = dict(box.__dict__)
            orig_do = [o for ob, at, o in rec['originals'] if ob is agent_kit.Signer and at == 'do'][0]
            self.assertIs(chm.original_sdk_do(), orig_do)
            self.assertIs(agent_kit.Signer.__dict__['do'], rec['refs']['do'][1])
            self.assertIs(agent_kit.agent_app, rec['refs']['agent_app'][1])
            self.assertTrue(chm.install_ready(self.root))
            self.assertIsNone(box.handler('a2a'))                       # default HOLD: no phase
            # foreign/unsigned authority: wrong key -> phase refused, still HOLD
            bad = ss.SaleRuntime(box, agent_kit.Toolbox, self.root, self.sd, 'fixture', clock=lambda: type(self).now,
                                 shop=SHOP, authority_key=b'x' * 32, hold_ext=chm)
            ss._wj(self.sd / 'SALE_SERVICE_ACTIVATION.json', self.activation())
            self.assertNotEqual(bad.load(), []); self.assertIsNone(box.handler('a2a'))
            rt = self._rt(box); self.assertEqual(rt.load(), [])
            during = chm.install_ready(self.root)
            self.assertTrue(during)
            for n in ('run', 'call', 'forge', 'handler'):               # exact _BOX_GUARDS funcs untouched
                self.assertIs(box.__dict__[n], guards[n])
            self.assertEqual(box.handler('a2a'), ss.SERVICE_TOOL)       # phase reached through the exact HOLD func
            self.assertIsNone(box.handler('other'))
            with self.assertRaises(chm.MaintenanceClosed):
                box.call('generic_sku_checkout', {})
            with self.assertRaises(chm.MaintenanceClosed):
                box.run('x')
            # Signer: sign_jwt without a sale permit stays HOLD-refused
            with self.assertRaises(Exception):
                self.signer.do({'op': 'sign_jwt', 'cap': 'nope'})
            # held selected unit inserted in DB -> phase closes (read-only check)
            real = chm.legacy_unit_held
            chm.legacy_unit_held = lambda root, unit: True
            try:
                self.assertIsNone(box.handler('a2a'))
            finally:
                chm.legacy_unit_held = real
            self.assertEqual(box.handler('a2a'), ss.SERVICE_TOOL)
            # deleted approval -> install not ready -> phase refused
            raw = ap.read_bytes(); ap.unlink()
            self.assertFalse(chm.install_ready(self.root)); self.assertIsNone(box.handler('a2a'))
            ap.write_bytes(raw)
            self.assertTrue(chm.install_ready(self.root))
            rt.close('test'); rt = None
            self.assertIsNone(box.handler('a2a'))
            after_close = chm.install_ready(self.root); self.assertTrue(after_close)
            print('\nHID_SAFE', json.dumps({'install_ready_during': during, 'after_close': after_close,
                                            'original_sdk_do_is_install_original': True, 'box_guards_exact': True}))
        finally:
            if rt is not None:
                rt.close('cleanup')
            if rec is not None:
                chm._rollback(rec); chm._INSTALL = None
        self.assertIsNone(box.handler('a2a'))                           # after rollback: still no phase
        self.assertIs(agent_kit.Signer.__dict__['do'], orig_do)


if __name__ == '__main__':
    unittest.main()
