"""SERVICE_IMPLEMENT offline execution: real public agent_app over HTTP (uvicorn, 127.0.0.1) -> HOLD app (installed
hold_maintenance wrappers applied to THROWAWAY subclasses; global SDK untouched) -> existing initialised HOLD Toolbox
-> sale_service seam -> native_sale -> original forge_runner subprocess -> HTTP Signer -> SDK sign_jwt (ephemeral key).
Reuses test_sale_native.NativeSale sandbox (temp root byte-copies, fake Market with REAL cert of u-dd53f4c44960,
deny-by-default: only GET inventory/listings). FIXTURE price = historical expired proposal9692 at FIXTURE clock;
FIXTURE cost approval. JWTs are never printed; only safe assertions."""
import copy, json, os, socket, subprocess, sys, tempfile, threading, time, types, unittest, urllib.error, urllib.request, uuid
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import test_sale_native as original  # noqa: E402
import sale_native as sn, sale_service as ss  # noqa: E402
import agent_kit, maroo, market_kit as mk, hold_maintenance as hm  # noqa: E402
SKU, UNIT, SHOP, URL = original.SKU, original.UNIT, original.SHOP, 'https://fixture.invalid'
HoldSigner = type('HoldSigner', (agent_kit.Signer,), {}); HoldSigner.do = hm._patch_signer_do(HoldSigner)
HoldToolbox = type('HoldToolbox', (agent_kit.Toolbox,), {}); HoldToolbox.__init__ = hm._patch_toolbox_init(HoldToolbox)
hold_agent_app = hm._patch_agent_app(agent_kit.agent_app)
REF = {}


class Mind:
    def __init__(self):
        self.events = []

    def deliver(self, ev):
        self.events.append(ev.kind if hasattr(ev, 'kind') else 'a2a')
        ev.answer = {'reply': 'mind: no sale', 'state': 'rejected'}; ev.done.set()
        return ev


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


def find(x, key):
    if isinstance(x, dict):
        if key in x:
            return x[key]
        x = list(x.values())
    if isinstance(x, list):
        for v in x:
            r = find(v, key)
            if r is not None:
                return r
    return None


class SaleService(original.NativeSale):
    test_0_real_cert_crypto_and_anchor = test_1_positive_then_identical_retry = None
    test_2_neg_held_same_sku_outside_release = test_3_neg_arbitrary_jwt_on_allowed_tool = None
    test_4_neg_expired_native_price_ttl = test_5_other_held_units_blocked = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.signer.http.shutdown(); cls.signer.http.server_close()
        cls.signer = ss.service_signer_class(HoldSigner, agent_kit.Signer, REF)({'shop': cls.wallet}, cls.root)
        cls.now = cls.clock

    def setUp(self):
        super().setUp()
        import shutil
        shutil.copyfile(original.ROOT / 'demand_checkout_records/Ge7c7a1f6.json', self.root / 'demand_checkout_records/Ge7c7a1f6.json')
        type(self).now = self.clock
        self.sd = Path(tempfile.mkdtemp(prefix='svc_state_'))

    def activation(self, **kw):
        a = {'schema': ss.SCHEMA, 'activation_id': uuid.uuid4().hex, 'opened_by': 'parent', 'sku': SKU, 'unit': UNIT,
             'grade': 'C', 'price': 9692, 'shop_url': URL, 'created_at': self.clock, 'not_after': self.clock + 600,
             'price_source': {'kind': 'FIXTURE', 'note': 'FIXTURE historical expired proposal9692; not fresh official'},
             'cost_approval': {'kind': 'FIXTURE_EXPLICIT_OFFLINE', 'note': 'FIXTURE; production COST BLOCKED'}}
        a.update(kw)
        return a

    def rig(self, act=True):
        ctx = {'signer': self.signer, 'market': self.market.url, 'name': SHOP, 'shop_url': URL,
               'tokens': {'shop': self.token}, 'addresses': {'shop': self.wallet.address}}
        box = HoldToolbox(self.root, ctx)
        if act:
            ss._wj(self.sd / 'SALE_SERVICE_ACTIVATION.json', act if isinstance(act, dict) else self.activation())
        rt = ss.SaleRuntime(box, agent_kit.Toolbox, self.root, self.sd, 'fixture', clock=lambda: type(self).now, shop=SHOP)
        REF['rt'] = rt
        self.load_problems = rt.load()
        mind = Mind()
        port = free_port()
        agent_kit.serve(ss.service_app(hold_agent_app, self.root, SHOP, mind, box, ['http://127.0.0.1:%d' % port], rt), port)
        for _ in range(100):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/.well-known/agent-card.json' % port, timeout=2).read(); break
            except Exception:
                time.sleep(0.1)
        self.box, self.rt, self.mind, self.app_url = box, rt, mind, 'http://127.0.0.1:%d/' % port
        return rt

    def post(self, data, frm='buyer-fixture'):
        body = {'jsonrpc': '2.0', 'id': 1, 'method': 'message/send', 'params': {'message': {
            'messageId': uuid.uuid4().hex, 'role': 'user', 'parts': [{'kind': 'data', 'data': data}],
            'metadata': {'from': frm}}}}
        r = urllib.request.Request(self.app_url, data=json.dumps(body).encode(), headers={'content-type': 'application/json'})
        try:
            with urllib.request.urlopen(r, timeout=180) as f:
                return f.status, json.loads(f.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b'{}')

    def sale(self, data, frm='buyer-fixture'):
        return self.run_tool(lambda: self.post(data, frm), self.clock)

    def assert_jwt(self, resp, frm='buyer-fixture'):
        res = resp['result']
        jwt, task = find(res, 'checkout_jwt'), res.get('id')
        q = mk.jwt_payload(jwt, self.wallet.address)                       # signature recovery to the ephemeral shop key
        self.assertIsInstance(q, dict)
        self.assertEqual((q['unit'], q['item'], q['price'], q['claim'], q['shop_url'], q['task']), (UNIT, SKU, 9692, 'C', URL, task))
        self.assertTrue(sn.verify_cert({'cert': q['cert'], 'unit': UNIT, 'sku': SKU}, SKU, SHOP))
        self.assertLess(q['iat'], self.rt.activation['not_after'])
        rec = [json.loads(l) for l in (self.sd / 'SERVER_CAP_RECORD.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([(r['task'], r['buyer_claim'], r['unit']) for r in rec], [(task, frm, UNIT)])
        print('\nSAFE_POSITIVE', json.dumps({'http_post': True, 'a2a_task': task, 'jwt_sig_recovers_shop': True, 'unit': q['unit'],
              'item': q['item'], 'price': q['price'], 'claim': q['claim'], 'shop_url': q['shop_url'], 'task_bound': True,
              'cert_crypto': True, 'iat_lt_not_after': True, 'buyer_claim_in_server_record': frm, 'jwt_printed': False}))
        return task

    def test_a_default_hold_without_activation(self):
        self.rig(act=False)
        self.assertEqual(self.load_problems, ['activation_absent'])
        st, _ = self.sale({'sku': SKU})
        self.assertEqual(st, 503)
        with self.assertRaises(hm.MaintenanceClosed):
            self.box.call(sn.TOOL, {})
        self.assertEqual(self.signs, [])
        print('\nHOLD_DEFAULT', json.dumps({'post_status': st, 'signs': len(self.signs)}))

    def test_b_positive_then_duplicate_then_departure(self):
        self.rig()
        self.assertEqual(self.load_problems, [])
        st, r = self.sale({'sku': SKU})
        self.assertEqual(st, 200)
        self.assert_jwt(r)
        self.assertEqual(self.signs, ['sign_jwt'])
        st2, r2 = self.sale({'sku': SKU}, frm='buyer-two')                   # another order for the same unit
        self.assertIsNone(find(r2, 'checkout_jwt'))
        self.assertEqual(self.rt.refusals[-1], 'unit_already_obligated')
        self.market.units = []                                              # inventory departure after the sale
        self.sale({'sku': SKU}, frm='buyer-three')
        self.assertEqual(self.rt.refusals[-1], 'inventory_unit_absent')
        self.assertEqual(self.signs, ['sign_jwt'])
        print('\nAFTER_SALE_NEGATIVES', json.dumps(self.rt.refusals))

    def test_c_concurrent_duplicate_orders(self):
        self.rig()
        out = {}

        def go(i):
            out[i] = self.post({'sku': SKU}, frm='buyer-%d' % i)
        def both():
            ts = [threading.Thread(target=go, args=(i,)) for i in range(3)]
            [t.start() for t in ts]; [t.join(240) for t in ts]
        self.run_tool(both, self.clock)
        done = [i for i in out if find(out[i][1], 'checkout_jwt')]
        self.assertEqual(len(done), 1)
        self.assertEqual(self.signs, ['sign_jwt'])
        self.assertTrue(set(self.rt.refusals) <= {'unit_order_in_flight', 'unit_already_obligated'} and len(self.rt.refusals) == 2)
        print('\nCONCURRENT', json.dumps({'completed': len(done), 'refusals': self.rt.refusals, 'signs': self.signs}))

    def test_d_negatives_zero_sign(self):
        self.rig()
        fake = 'eyJhbGciOiJFSVAxOTEifQ.eyJzdWIiOiJ4In0.c2lnbmF0dXJlZmFrZQ'
        self.sale({'sku': SKU, 'checkout_jwt': fake})
        self.sale({'sku': SKU, 'tool': 'other_tool'})
        self.sale({'sku': SKU, 'op': 'pay'})
        self.sale({'sku': 'Gfb75cab6'})
        other = copy.deepcopy(original.real_unit()); other['unit'] = 'u-0000000000aa'
        self.market.units = [other]
        self.sale({'sku': SKU})                                              # same SKU, other unit only
        self.market.units = [other, original.real_unit()]
        self.sale({'sku': SKU})                                              # native would pick the first one
        g = original.real_unit(); g['grade'] = 'B'; self.market.units = [g]
        self.sale({'sku': SKU})                                              # grade mismatch
        self.market.units = [original.real_unit()]
        self.box.ctx['shop_url'] = 'https://attacker.invalid'
        self.sale({'sku': SKU}); self.box.ctx['shop_url'] = URL                # changed URL
        with self.assertRaises(hm.MaintenanceClosed):
            self.box.call('adaptive_price_refresh', {})                       # other tool stays HOLD
        sig = self.signer

        def raw(cap, op, q=None):
            b = json.dumps({'cap': cap, 'op': op, 'role': 'shop', 'payload': q or {}}).encode()
            with urllib.request.urlopen(urllib.request.Request(sig.url, data=b), timeout=20) as f:
                return json.loads(f.read())
        perm = {'wallet': ['sign_jwt', 'pay', 'sign'], 'identity': ['shop']}
        r0 = len(sig.refusals)
        out = {}

        def foreign():
            out['cap'] = sig.grant(sn.TOOL, perm, 30)                         # foreign thread, no owned scope
        def direct():
            t = threading.Thread(target=foreign); t.start(); t.join()
            out['foreign'] = raw(out['cap'], 'sign_jwt', {'x': 1})
            g = sn.gate(self.root, {'units': self.market.units}, {SKU: UNIT}, {'task_id': 'direct-task-01', 'data': {'sku': SKU}}, SHOP, self.clock)
            sig.open_scope(sn.Permit(g, SHOP, URL)); cap = sig.grant(sn.TOOL, perm, 30); sig.close_scope()
            out['ops'] = [raw(cap, op, {'to': '0x' + '0' * 40, 'wei': 1}) for op in ('pay', 'sign', 'pay_x402')]
            type(self).now = g['deadline'] + 1                               # stale permit (and activation expired)
            out['stale'] = raw(cap, 'sign_jwt', {})
            out['closed_after_ttl'] = not self.rt.is_open()                 # activation TTL passed -> closed (readback)
        self.run_tool(direct, self.clock)
        type(self).now = self.clock
        print('\nNEGATIVE_REFUSALS', json.dumps({'service': self.rt.refusals, 'signer': sig.refusals[r0:]}))
        self.assertEqual(self.rt.refusals[:8], ['args_not_strict', 'args_not_strict', 'args_not_strict', 'sku_not_activated',
                                                'inventory_unit_absent', 'held_unit_outside_release', 'grade_mismatch',
                                                'shop_url_changed'])
        self.assertEqual(sig.refusals[r0:], ['no_owned_scope', 'op_not_allowed', 'op_not_allowed', 'op_not_allowed', 'deadline_expired'])
        self.assertTrue(out['closed_after_ttl']); self.assertTrue(self.rt.closed)
        st, _ = self.sale({'sku': SKU}); self.assertEqual(st, 503)
        self.assertEqual(self.signs, [])
        self.assertFalse((self.sd / 'SERVER_CAP_RECORD.jsonl').exists())

    def test_e_rollback_other_process_closes_loaded_runtime(self):
        self.rig()
        st, r = self.sale({'sku': SKU}); self.assert_jwt(r)
        p = subprocess.run([sys.executable, str(HERE / 'sale_service.py'), 'rollback', '--state-dir', str(self.sd),
                            '--activation-id', self.rt.activation['activation_id'], '--wait', '15'],
                           capture_output=True, text=True, timeout=60)
        print('\nROLLBACK_CHILD', p.returncode, p.stdout.strip(), p.stderr.strip()[-300:])
        self.assertEqual(p.returncode, 0)
        ack = json.loads(p.stdout)
        self.assertTrue(ack['runtime_ack']); self.assertEqual(ack['runtime_pid'], os.getpid()); self.assertNotEqual(ack['rollback_pid'], os.getpid())
        self.assertEqual(ack['obligations_preserved'], 1)
        self.assertTrue(self.rt.closed)
        st2, _ = self.sale({'sku': SKU}, frm='after-rollback')
        self.assertEqual(st2, 503)
        with self.assertRaises(hm.MaintenanceClosed):
            self.box.call(ss.SERVICE_TOOL, {})
        self.assertEqual(self.signs, ['sign_jwt'])
        self.assertEqual(len((self.sd / 'SERVER_CAP_RECORD.jsonl').read_text(encoding='utf-8').splitlines()), 1)
        rt2 = ss.SaleRuntime(HoldToolbox(self.root, dict(self.box.ctx)), agent_kit.Toolbox, self.root, self.sd, 'fixture', clock=lambda: self.clock)
        self.assertEqual(rt2.load(), ['revoked'])                             # sticky for this activation_id


if __name__ == '__main__':
    unittest.main(verbosity=2)
