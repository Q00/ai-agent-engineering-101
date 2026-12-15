"""COMPLETION_20261201 slices 1-4 over the SAME offline sandbox (test_sale_service.SaleService): authority, corrected
cost contract, handoff drift, one-SKU card + honest conversation, cross-process claim, same-task, native price provider,
CLI subprocess serve -> HTTP sale -> rollback ACK. FIXTURE values only; no JWT printed."""
import json, os, shutil, subprocess, sys, tempfile, time, unittest, unittest.mock, urllib.request, uuid
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import test_sale_service as base  # noqa: E402
from test_sale_service import original, sn, ss, maroo, mk, SKU, UNIT, SHOP, URL, KEY, find, free_port  # noqa: E402


class Slices(base.SaleService):
    test_a_default_hold_without_activation = test_b_positive_then_duplicate_then_departure = None
    test_c_concurrent_duplicate_orders = test_d_negatives_zero_sign = None
    test_e_rollback_other_process_closes_loaded_runtime = None

    def test_f_authority_fail_closed(self):
        self.rig_key = None
        self.rig(); self.assertIn('authority_key_absent', self.load_problems)
        self.rig_key = KEY
        bad = self.activation(); bad['price'] += 1                           # tampered after signing
        self.rig(bad); self.assertIn('authority_mac', self.load_problems)
        self.rig(self.activation(key=None, opened_by='parent')); self.assertIn('authority_absent', self.load_problems)
        self.rig(self.activation(key=os.urandom(32))); self.assertIn('authority_mac', self.load_problems)
        for k, v in (('root', str(original.ROOT)), ('source_closure', '0' * 64), ('wallet', '0x' + '1' * 40)):
            b = ss.binding(self.root, self.wallet.address, URL, self.market.url, 1); b[k] = v
            self.rig(self.activation(bind=b)); self.assertIn('authority_bind', self.load_problems)
        self.assertIn('fixture_on_real_root', ss.environment_problems('fixture', original.ROOT, self.market.url))
        self.assertIn('fixture_on_official_market', ss.environment_problems('fixture', self.root, 'https://market.ourolabs.ai'))
        self.assertIn('production_requires_real_root', ss.environment_problems('production', self.root, 'https://market.ourolabs.ai'))
        self.assertIn('production_requires_official_market', ss.environment_problems('production', original.ROOT, self.market.url))
        self.assertEqual(self.signs, [])

    def test_g_cost_contract_real_fields(self):
        u = dict(original.real_unit(), cost=7742)
        inv = lambda **k: dict({'units': [u, {'unit': 'u-x', 'kind': 'goods', 'cost': 3190, 'grade': 'C', 'sku': 'Gx'},
                                          {'unit': 'u-f', 'kind': 'food', 'cost': 5860, 'grade': 'B', 'sku': 'Gf'}],
                                'storage_due_with_next_lot': 0, 'storage_per_day': 0.12, 'storage_charged_every_seconds': 3600}, **k)
        c = ss.cost_check(inv(), 9692, UNIT)
        self.assertGreater(c['net'], 0); self.assertEqual(c['goods_base'], 3190 + 7742)            # food is not the base
        self.assertGreater(c['future_storage_upper'], 0); self.assertEqual(c['shop_fee'], maroo.fees(9692)['shop'])
        self.assertIn('UNVERIFIED', c['disclosure']); self.assertFalse(any('verified' in k.lower() for k in c))
        nodue = {k: v for k, v in inv().items() if k != 'storage_due_with_next_lot'}
        for bad, why in ((inv(storage_due_with_next_lot=None), 'cost_fresh_due_absent'), (nodue, 'cost_fresh_due_absent'),
                         (inv(storage_per_day=None), 'cost_storage_rate_absent'),
                         (inv(storage_charged_every_seconds=0), 'cost_storage_interval_absent'),
                         (inv(storage_due_with_next_lot=5296), 'cost_net_not_positive'),
                         (inv(units=[dict(u, cost=9000)]), 'cost_unit_bound_drift'),
                         (inv(units=[dict(u, kind='food')]), 'cost_unit_bound_drift')):
            with self.assertRaises(sn.Refuse) as e:
                ss.cost_check(bad, 9692, UNIT)
            self.assertEqual(str(e.exception), why)
        self.assertFalse(hasattr(ss, 'DUE_CONTRACT_VERIFIED')); self.assertFalse(hasattr(ss, 'DUE_KEYS'))

    def test_h_handoff_drift_withholds_jwt_keeps_obligation(self):
        self.rig()
        real = sn.native_sale

        def drifting(*a, **k):
            v = real(*a, **k); self.market.due = 5296; return v             # fresh due rises between sign and handoff
        try:
            with unittest.mock.patch.object(ss.sn, 'native_sale', drifting):
                st, r = self.sale({'sku': SKU})
        finally:
            pass
        self.assertIsNone(find(r, 'checkout_jwt')); self.assertEqual(self.signs, ['sign_jwt'])
        self.assertEqual(self.rt.refusals[-1], 'handoff_withheld:cost_net_not_positive')
        self.assertEqual(self.rt.obligation_count(), 1)
        j = [json.loads(l)['event'] for l in (self.sd / 'SIGN_JOURNAL.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual(j, ['PRESIGN', 'SIGNED', 'HANDOFF_WITHHELD'])
        self.market.due = 0
        self.sale({'sku': SKU}, frm='buyer-two'); self.assertEqual(self.rt.refusals[-1], 'unit_already_obligated')
        self.assertEqual(self.signs, ['sign_jwt'])

    def test_i_card_one_sku_and_honest_conversation(self):
        self.rig(act=False)
        hold = json.loads(urllib.request.urlopen(self.app_url + '.well-known/agent-card.json', timeout=10).read())
        self.assertNotEqual(hold.get('products'), ss.card_products(self.activation()))
        self.rig()
        c = json.loads(urllib.request.urlopen(self.app_url + '.well-known/agent-card.json', timeout=10).read())
        self.assertEqual(c['products'], [{'sku': SKU, 'unit': UNIT, 'grade': 'C', 'price': 9692}])
        self.assertEqual(c['wallets'], {'shop': self.wallet.address}); self.assertTrue(c['supportedInterfaces'])
        sk = [s for s in c['skills'] if s.get('id') == ss.SERVICE_TOOL][0]
        self.assertEqual(sk['inputSchema']['required'], ['sku'])
        st, r = self.sale('hello, can you tell me a joke?')
        self.assertIsNone(find(r, 'checkout_jwt')); self.assertEqual(self.rt.refusals[-1], 'unsupported_request')
        self.assertNotIn('checkout issued', json.dumps(r)); self.assertEqual(self.signs, [])

    def test_j_cross_process_atomic_claim(self):
        code = ('import sys,time;sys.path[:0]=[%r];import sale_service as ss;t=float(sys.argv[2]);'
                'time.sleep(max(0,t-time.time()));print(ss.claim_unit(%r,%r,sys.argv[1]))') % (str(HERE), str(self.sd), UNIT)
        t0 = time.time() + 4
        ps = [subprocess.Popen([sys.executable, '-c', code, 'task-%d' % i, str(t0)], stdout=subprocess.PIPE, text=True) for i in range(6)]
        out = [p.communicate(timeout=60)[0].strip() for p in ps]
        print('\nCLAIM_RACE', out)
        self.assertEqual(out.count('won'), 1); self.assertEqual(out.count('taken'), 5)
        self.assertEqual(ss.claim_unit(self.sd, UNIT, 'task-x'), 'taken')    # no stale steal, ever

    def test_k_same_task_never_signs_twice(self):
        self.rig()
        a = {'task_id': 'task-same-0001', 'data': {'sku': SKU}}
        r1 = self.run_tool(lambda: self.rt.handle(a), self.clock)
        self.assertEqual(r1['state'], 'completed')
        r2 = self.run_tool(lambda: self.rt.handle(a), self.clock)
        self.assertEqual(r2['data']['refused'], 'task_already_signed'); self.assertTrue(r2['data']['jwt_sha256'])
        self.assertEqual(self.signs, ['sign_jwt'])

    def test_l_native_price_provider(self):
        price, src = ss.provide_price(self.root, SKU, UNIT, 'C', self.clock, 'fixture')
        self.assertEqual(price, sn.price_facts(self.root, SKU, UNIT, 'C', self.clock)['reader_price'])
        self.assertEqual(src['reader_mode'], 'active'); self.assertEqual(src['kind'], 'FIXTURE')
        for args, why in (((SKU, UNIT, 'C', src['ttl_expires_at'] + 1, 'fixture'), 'price_reader_not_active'),
                          (('Gfb75cab6', UNIT, 'C', self.clock, 'fixture'), 'price_sku_unit_grade_mismatch'),
                          ((SKU, UNIT, 'B', self.clock, 'fixture'), 'price_sku_unit_grade_mismatch'),
                          ((SKU, 'u-0000000000aa', 'C', self.clock, 'fixture'), 'price_sku_unit_grade_mismatch')):
            with self.assertRaises(sn.Refuse) as e:
                ss.provide_price(self.root, *args)
            self.assertEqual(str(e.exception), why)
        a = self.activation(not_after=src['ttl_expires_at'] + 1)
        self.assertIn('ttl_renewal_beyond_price_ttl', ss.validate_activation(a, 'fixture', self.clock))
        self.rig()
        pp = self.root / 'adaptive_price_proposal.json'; old = pp.read_bytes()
        try:
            pp.write_bytes(old + b' ')                                       # source drift after activation
            self.sale({'sku': SKU}); self.assertEqual(self.rt.refusals[-1], 'price_source_drift')
        finally:
            pp.write_bytes(old)
        self.assertEqual(self.signs, [])

    def test_m_cli_subprocess_serve_sale_and_rollback(self):
        root2 = Path(tempfile.mkdtemp(prefix='svc_root_')) / 'root'
        shutil.copytree(self.root, root2)
        whex = os.urandom(32).hex(); w = maroo.Wallet.from_hex(whex)
        tmp = Path(tempfile.mkdtemp(prefix='svc_cli_'))
        (tmp / 'key').write_bytes(KEY); (tmp / 'wallet').write_text(whex)
        port = free_port(); url = 'http://127.0.0.1:%d' % port
        price, src = ss.provide_price(root2, SKU, UNIT, 'C', self.clock, 'fixture')   # expired 9692: fixture clock only
        now = self.clock
        act = ss.sign_authority({'schema': ss.SCHEMA, 'activation_id': uuid.uuid4().hex, 'sku': SKU, 'unit': UNIT, 'grade': 'C',
                                 'price': price, 'shop_url': url, 'created_at': now, 'not_after': min(now + 600, src['ttl_expires_at']),
                                 'price_source': src, 'bind': ss.binding(root2, w.address, url, self.market.url, 1)}, KEY)
        (tmp / 'act.json').write_text(json.dumps(act))
        (tmp / 'cfg.json').write_text(json.dumps({'root': str(root2), 'market': self.market.url, 'token': self.token,
                                                  'wallet_hex_file': str(tmp / 'wallet'), 'port': port, 'shop': SHOP,
                                                  'fixture_clock': self.clock}))
        sd = tmp / 'state'
        argv = [sys.executable, str(HERE / 'sale_service.py'), 'start', '--mode', 'fixture', '--activation', str(tmp / 'act.json'),
                '--authority-key-file', str(tmp / 'key'), '--state-dir', str(sd), '--fixture-config', str(tmp / 'cfg.json')]
        srv = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(300):
                if (sd / 'READY.json').exists() or srv.poll() is not None:
                    break
                time.sleep(0.1)
            ready = json.loads((sd / 'READY.json').read_text())
            self.assertNotEqual(ready['pid'], os.getpid())       # venv launcher: real server pid is a child of srv
            card = json.loads(urllib.request.urlopen(url + '/.well-known/agent-card.json', timeout=10).read())
            self.assertEqual(card['products'], [{'sku': SKU, 'unit': UNIT, 'grade': 'C', 'price': price}])
            st, r = self.post({'sku': SKU}, url=url + '/')
            jwt = find(r['result'], 'checkout_jwt'); q = mk.jwt_payload(jwt, w.address)
            self.assertEqual((q['unit'], q['item'], q['price'], q['shop_url'], q['task']), (UNIT, SKU, price, url, r['result']['id']))
            rb = subprocess.run([sys.executable, str(HERE / 'sale_service.py'), 'rollback', '--state-dir', str(sd), '--wait', '20'],
                                capture_output=True, text=True, timeout=60)
            ack = json.loads(rb.stdout)
            self.assertEqual(rb.returncode, 0); self.assertEqual(ack['runtime_pid'], ready['pid']); self.assertEqual(ack['obligations_preserved'], 1)
            self.assertEqual(srv.wait(30), 0)
            print('\nCLI_SUBPROCESS', json.dumps({'server_pid_ack': True, 'card_one_sku': True, 'jwt_sig_recovers_shop': True,
                                                  'rollback_exit': rb.returncode, 'server_exit': srv.returncode, 'jwt_printed': False}))
        finally:
            if srv.poll() is None:
                srv.kill()
            o, e = srv.communicate(timeout=30)
            print('\nCLI_SERVER_STDERR_TAIL', e[-1500:])


if __name__ == '__main__':
    unittest.main(verbosity=2)
