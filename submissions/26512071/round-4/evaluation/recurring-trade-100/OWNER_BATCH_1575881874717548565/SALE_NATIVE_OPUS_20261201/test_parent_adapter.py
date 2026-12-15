"""PRODUCTION_COMPOSITION_20261201T0240: parent HOLD-bootstrap injection adapter (sale_service_parent_adapter).
Capability-free parent bootstrap DOUBLE: a kit namespace whose Toolbox/Signer/agent_app are the REAL hold_maintenance
wrappers applied to throwaway subclasses of the genuine SDK classes (global SDK untouched), plus an hm double that only
records the install like hold_maintenance.install does (kit, root, originals). Ephemeral wallet + fake contract market
(reused from test_sale_service / test_sale_native). The adapter never serves: the parent-double serves the returned app."""
import json, os, sys, types, unittest, uuid
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import test_sale_service as base  # noqa: E402
import sale_service as ss  # noqa: E402
import agent_kit, hold_maintenance as hm  # noqa: E402

SKU, UNIT, SHOP, URL, KEY = base.SKU, base.UNIT, base.SHOP, base.URL, base.KEY
GLOBAL = (agent_kit.Signer.__dict__['do'], agent_kit.Toolbox.__dict__['__init__'], agent_kit.agent_app)


def parent_double(root):
    """What PARENT_HOLD_LAUNCH/bootstrap_hold provides, minus capabilities: HOLD-wrapped kit + install record."""
    kit = types.SimpleNamespace(Toolbox=base.HoldToolbox, Signer=base.HoldSigner, agent_app=base.hold_agent_app,
                                serve=agent_kit.serve, __file__=agent_kit.__file__)
    rec = {'kit': kit, 'root': str(root), 'originals': [(base.HoldSigner, 'do', lambda s, req: agent_kit.Signer.do(s, req))]}  # call-time: run_tool counts signs
    hmd = types.SimpleNamespace(_INSTALL=rec, install_ready=lambda r: Path(r) == Path(root),
                                MaintenanceClosed=hm.MaintenanceClosed, __file__='<parent-double>')
    return kit, hmd


class ParentAdapter(base.SaleService):
    pass


for _n in [n for n in dir(base.SaleService) if n.startswith('test_')]:
    setattr(ParentAdapter, _n, None)                       # existing suites run separately; only adapter tests here


def _t(f):
    setattr(ParentAdapter, f.__name__, f)
    return f


def compose(self, act=True, acc=True, mode='fixture', kit=None, hmd=None, signer=None, key=KEY, **acc_kw):
    import sale_service_parent_adapter as pa
    k, h = parent_double(self.root)
    kit, hmd = kit or k, hmd or h
    prep = pa.prepare(kit, hmd, self.root)
    sig = signer if signer is not None else (prep['signer_class']({'shop': self.wallet}, self.root) if prep['ok'] else None)
    ctx = {'signer': sig, 'market': self.market.url, 'name': SHOP, 'shop_url': URL,
           'tokens': {'shop': self.token}, 'addresses': {'shop': self.wallet.address}}
    box = kit.Toolbox(self.root, ctx)
    a = self.activation() if act is True else act
    if a:
        ss._wj(self.sd / 'SALE_SERVICE_ACTIVATION.json', a)
    accept = None
    if acc:
        accept = pa.parent_acceptance(a.get('activation_id') if a else None, mode, key, **acc_kw)
    r = pa.compose(kit, hmd, self.root, box, prep, mode=mode, state_dir=self.sd, authority_key=key, acceptance=accept,
                   name=SHOP, mind=base.Mind(), public=[URL], clock=lambda: type(self).now)
    self.box, self.prep, self.res = box, prep, r
    return r


@_t
def test_p0_no_acceptance_stays_hold(self):
    r = compose(self, acc=False)
    self.assertEqual(r['state'], 'HOLD'); self.assertIn('parent_injection_not_accepted', r['problems'])
    self.assertIsNone(r['app']); self.assertIsNone(r['runtime'])
    with self.assertRaises(hm.MaintenanceClosed):
        self.box.call(ss.SERVICE_TOOL, {'data': {'sku': SKU}})      # HOLD instance denial untouched
    self.assertEqual(self.signs, [])


@_t
def test_p1_production_refuses_offline_doubles(self):
    r = compose(self, mode='production')
    self.assertEqual(r['state'], 'HOLD')
    for p in ('production_kit_not_sdk_module', 'production_hold_module_not_hold_maintenance'):
        self.assertIn(p, r['problems'])
    self.assertIsNone(r['app'])


@_t
def test_p2_acceptance_must_bind_activation_mac_and_source(self):
    a = self.activation()
    for kw, why in (({'activation_id': uuid.uuid4().hex}, 'parent_acceptance_activation'),
                    ({'source_closure_sha': '0' * 64}, 'parent_acceptance_source'),
                    ({'tamper': True}, 'parent_acceptance_mac')):
        self.sd = Path(str(self.sd) + 'x'); self.sd.mkdir()
        import sale_service_parent_adapter as pa
        acc = pa.parent_acceptance(a['activation_id'], 'fixture', KEY)
        if 'activation_id' in kw:
            acc = pa.parent_acceptance(kw['activation_id'], 'fixture', KEY)
        if 'source_closure_sha' in kw:
            acc = ss.sign_authority(dict({k: v for k, v in acc.items() if k != 'authority'}, source_closure_sha='0' * 64), KEY)
        if 'tamper' in kw:
            acc = dict(acc, mode='production')
        k, h = parent_double(self.root)
        prep = pa.prepare(k, h, self.root)
        box = k.Toolbox(self.root, {'signer': prep['signer_class']({'shop': self.wallet}, self.root), 'market': self.market.url,
                                    'name': SHOP, 'shop_url': URL, 'tokens': {'shop': self.token},
                                    'addresses': {'shop': self.wallet.address}})
        ss._wj(self.sd / 'SALE_SERVICE_ACTIVATION.json', a)
        r = pa.compose(k, h, self.root, box, prep, mode='fixture', state_dir=self.sd, authority_key=KEY, acceptance=acc,
                       name=SHOP, mind=base.Mind(), public=[URL], clock=lambda: type(self).now)
        self.assertEqual(r['state'], 'HOLD', why); self.assertIn(why, r['problems'])
    self.assertEqual(self.signs, [])


@_t
def test_p3_unaccepted_unit_and_unguarded_signer_hold(self):
    r = compose(self, act=self.activation(unit='u-000000000000'))
    self.assertEqual(r['state'], 'HOLD'); self.assertIn('not_the_one_unit', r['problems'])
    self.sd = Path(str(self.sd) + 'y'); self.sd.mkdir()
    r = compose(self, signer=base.HoldSigner({'shop': self.wallet}, self.root))     # plain HOLD signer, not prepared
    self.assertEqual(r['state'], 'HOLD'); self.assertIn('signer_not_prepared_service_class', r['problems'])
    self.sd = Path(str(self.sd) + 'z'); self.sd.mkdir()
    r = compose(self, hmd=types.SimpleNamespace(_INSTALL=None, install_ready=lambda r: False))
    self.assertEqual(r['state'], 'HOLD'); self.assertIn('hold_maintenance_not_installed_for_this_kit', r['problems'])
    self.assertEqual(self.signs, [])


@_t
def test_p4_positive_parent_serves_composed_app_then_rollback(self):
    r = compose(self)
    self.assertEqual((r['state'], r['problems']), ('COMPOSED', []))
    rt = r['runtime']; base.REF['rt'] = rt                     # parent-double: the signer ref is the adapter's ref
    self.assertIs(self.prep['runtime_ref'].get('rt'), rt)
    port = base.free_port()
    agent_kit.serve(r['app'], port)                            # the PARENT serves (adapter never does)
    import urllib.request, time
    for _ in range(100):
        try:
            card = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/.well-known/agent-card.json' % port, timeout=2).read()); break
        except Exception:
            time.sleep(0.1)
    self.assertEqual([p.get('sku') or p.get('id') for p in card['products']][:1], [SKU])
    self.rt, self.app_url = rt, 'http://127.0.0.1:%d/' % port
    st, resp = self.sale({'sku': SKU})
    self.assertEqual(st, 200); self.assert_jwt(resp)
    self.assertEqual(self.signs, ['sign_jwt'])
    self.sale({'sku': SKU}, frm='buyer-two')
    self.assertEqual(rt.refusals[-1], 'unit_already_obligated')
    ss._wj(self.sd / 'REVOCATION.json', {'activation_id': rt.activation['activation_id'], 'nonce': 'n'})
    self.assertFalse(rt.is_open())
    with self.assertRaises(hm.MaintenanceClosed):
        self.box.call(ss.SERVICE_TOOL, {'data': {'sku': SKU}})       # back to HOLD instance methods
    self.assertEqual(self.signs, ['sign_jwt'])
    self.assertTrue((self.sd / 'SIGN_JOURNAL.jsonl').exists())
    print('\nADAPTER_POSITIVE', json.dumps({'composed': True, 'parent_served': True, 'one_sign_jwt': True,
                                            'duplicate_refused': True, 'rollback_hold': True}))


@_t
def test_p5_global_sdk_untouched(self):
    compose(self)
    self.assertEqual(GLOBAL, (agent_kit.Signer.__dict__['do'], agent_kit.Toolbox.__dict__['__init__'], agent_kit.agent_app))


if __name__ == '__main__':
    unittest.main(verbosity=2)
