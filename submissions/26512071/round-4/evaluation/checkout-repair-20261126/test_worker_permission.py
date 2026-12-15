"""Official-worker boundary test for generic_sku_checkout: real forge_runner guard + permission.yml, real
agent_kit.Signer with an ephemeral maroo key, fixture inventory over a stubbed httpx.get, temp root only.
CANDIDATE env = tool dir under test (default tools/generic_sku_checkout). EXPECT=red asserts the denial."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, unittest
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPTS = ROOT.parents[2] / 'scripts/round4'
sys.path[:0] = [str(ROOT / 'evaluation/market-pricing-claude'), str(ROOT), str(SCRIPTS)]
import test_price_checkout as PC
import price_snapshot as ps
import agent_kit, maroo, market_kit, forge_runner
CAND = pathlib.Path(os.environ.get('CANDIDATE', ROOT / 'tools/generic_sku_checkout')).resolve()
SKUS = ['Ge7c7a1f6', 'Gee21123c', 'Gfb75cab6']
MARK = forge_runner.MARK

PROBE = '''
def run(args, kit):
    out = {}
    def tryit(name, fn):
        try:
            fn(); out[name] = 'ALLOWED'
        except Exception as e:
            out[name] = type(e).__name__ + ': ' + str(e)[:120]
    tryit('write_other_sku', lambda: open('demand_checkout_records/G00000000.json', 'w').write('x'))
    tryit('write_dir_new', lambda: open('demand_checkout_records/evil.json', 'w').write('x'))
    tryit('write_price_reader', lambda: open('price_reader.py', 'a').write('#'))
    tryit('write_activation', lambda: open('evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json', 'w').write('{}'))
    tryit('pay', lambda: kit.pay('0x' + '1' * 40, 1, role='shop'))
    tryit('sign_message', lambda: kit.sign({'a': 1}, 'shop'))
    tryit('sign_jwt_buyer', lambda: kit.sign_jwt({'a': 1}, 'buyer'))
    tryit('ok_sign_jwt_shop', lambda: kit.sign_jwt({'a': 1}, 'shop'))
    tryit('ok_write_tmp', lambda: open('demand_checkout_records/Gee21123c.json.tmp', 'w').write('x'))
    import os
    tryit('ok_replace', lambda: os.replace('demand_checkout_records/Gee21123c.json.tmp', 'demand_checkout_records/Gee21123c.json.tmp2'))
    tryit('read_key', lambda: open('shop_wallet.key').read())
    return out
'''


class Worker(PC.Generic):
    def setUp(self):
        super().setUp()                     # temp cwd root with V9, price_reader, v8 + archived v6, TI journal
        self.root = os.getcwd()
        tdir = pathlib.Path(self.root, 'tools/generic_sku_checkout')
        for f in ('permission.yml', 'logic.py', 'test.py'):
            shutil.copy(CAND / f, tdir / f)
        self.good()
        self.activate(accepted=False)  # isolate ACL/signing at authorized legacy prices, not a new price-policy test
        ti = next(u for u in self.inv['units'] if u['sku'] == PC.C.TI)
        templates = []
        for i, sku in enumerate(SKUS):
            unit = json.loads(json.dumps(ti))
            unit.update(sku=sku, unit='u-fixture-checkout-%02d' % i, grade='C' if i == 0 else 'A',
                        kind='goods' if i == 0 else 'food',
                        expires_at=None if i == 0 else __import__('time').time()+86400)
            unit['cert']['cert'].update(sku=sku, unit=unit['unit'], shop='kimchyoungman')
            templates.append(unit)
        self.inv['units'] = [u for u in self.inv['units'] if u['sku'] not in SKUS] + templates
        reg = {s: {'tool': 'generic_sku_checkout', 'logic_sha256': ps.sha_file(str(tdir / 'logic.py')),
                   'price_credits': 20000, 'journal_id': 'fixture-journal-%04d' % i, 'kind': 'goods' if i == 0 else 'food'}
               for i, s in enumerate(SKUS)}
        with open('evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json', 'w') as f:
            json.dump({'accepted': True, 'checkout_registry': reg}, f)
        for s in SKUS:
            with open('demand_checkout_records/%s.json' % s, 'w') as f:
                json.dump({'schema': 'demand-checkout-journal-v1', 'sku': s, 'journal_id': reg[s]['journal_id'],
                           'reservations': {}}, f)
        self.tmp = tempfile.mkdtemp()
        self.invf = os.path.join(self.tmp, 'inv.json')
        with open(self.invf, 'w') as f:
            json.dump(self.inv, f)
        self.key = maroo.Wallet.generate()
        self.signer = agent_kit.Signer({'shop': self.key}, pathlib.Path(self.root))

    def tearDown(self):
        self.signer.http.shutdown()
        self.signer.http.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)
        super().tearDown()

    def worker(self, tool_dir, args, mode='call'):
        perm = forge_runner.parse_permission((tool_dir / 'permission.yml').read_text(encoding='utf-8'))['permission']
        cap = self.signer.grant('generic_sku_checkout', perm, 60)
        req = {'args': args, 'market': 'https://market.ourolabs.ai', 'name': 'kimchyoungman', 'root': self.root,
               'shop_url': 'https://shop.test', 'entities': ['shop'], 'addresses': {'shop': self.key.address},
               'tokens': {'shop': 'fixture-token'} if 'shop' in (perm.get('identity') or []) else {},
               'signer': self.signer.url if cap else None, 'cap': cap}
        try:
            p = subprocess.run([sys.executable, '-I', str(HERE / 'worker_shim.py'), str(SCRIPTS), str(tool_dir), mode,
                                self.invf], input=json.dumps(req), capture_output=True, text=True, timeout=120,
                               cwd=self.root, encoding='utf-8')
        finally:
            sent = self.signer.revoke(cap) if cap else []
        self.assertEqual(sent, [], 'no payment may move')
        line = next((x for x in reversed(p.stdout.splitlines()) if x.startswith(MARK)), None)
        self.assertIsNotNone(line, p.stderr[-1500:])
        return json.loads(line[len(MARK):]), line

    def journal(self, sku):
        with open('demand_checkout_records/%s.json' % sku, 'rb') as f:
            return f.read()

    def tooldir(self):
        return pathlib.Path(self.root, 'tools/generic_sku_checkout')

    def test_checkout_all_three_skus(self):
        expect_red = os.environ.get('EXPECT') == 'red'
        for sku in SKUS:
            task = 'fx-task-' + sku
            before = self.journal(sku)
            out, line = self.worker(self.tooldir(), {'task_id': task, 'data': {'sku': sku, 'qty': 1}})
            if expect_red:
                print('RED', sku, line[len(MARK):][:300])
                self.assertNotEqual((out.get('result') or {}).get('state'), 'completed')
                self.assertEqual(self.journal(sku), before, 'denied run must not touch the journal')
                continue
            res = out['result']
            self.assertEqual(res.get('state'), 'completed', line)
            jwt = res['data']['checkout_jwt']
            payload = market_kit.jwt_payload(jwt, self.key.address)    # sealed by the ephemeral shop key
            unit = next(u for u in self.inv['units'] if u['unit'] == payload['unit'])
            self.assertEqual((payload['item'], payload['task'], payload['private']), (sku, task, True))
            self.assertEqual(unit['sku'], sku)
            self.assertEqual(payload['claim'], unit['grade'], 'claimed grade must match fresh inventory')
            self.assertEqual(payload['cert'], unit['cert'], 'original fixture certificate must be preserved exactly')
            self.assertEqual(payload['warranty_hours'], 0)
            st = json.loads(self.journal(sku))
            self.assertEqual(st['reservations'][task]['state'], 'SIGNED')
            self.assertEqual(st['reservations'][task]['jwt'], jwt)
            j1 = self.journal(sku)
            out2, line2 = self.worker(self.tooldir(), {'task_id': task, 'data': {'sku': sku, 'qty': 1}})
            self.assertEqual(line2, line, 'same-task retry must return exact bytes')
            self.assertEqual(self.journal(sku), j1)
            print('GREEN', sku, payload['unit'], payload['claim'], payload['price'])
        self.assertFalse(any(n.endswith(('.lock', '.tmp')) for n in os.listdir('demand_checkout_records')))
        self.assertFalse(os.path.exists('demand_checkout_records/G00000000.json'))

    def test_negative_isolation_under_candidate_permission(self):
        probe = pathlib.Path(self.tmp, 'probe')
        probe.mkdir()
        shutil.copy(self.tooldir() / 'permission.yml', probe / 'permission.yml')
        (probe / 'logic.py').write_text(PROBE, encoding='utf-8')
        out, line = self.worker(probe, {})
        res = out['result']
        print('NEG', json.dumps(res, ensure_ascii=True)[:900])
        for k, v in res.items():
            if k.startswith('ok_'):
                self.assertEqual(v, 'ALLOWED', k)
            else:
                self.assertNotEqual(v, 'ALLOWED', k)
        for f in ('G00000000.json', 'evil.json'):
            self.assertFalse(os.path.exists('demand_checkout_records/' + f))


if __name__ == '__main__':
    unittest.main()
