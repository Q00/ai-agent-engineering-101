"""Sell-phase admission: negatives (cost/cert/grade/expiry/nonce/budget/maintenance/drift/acquisition) and a real
uvicorn HTTP sandbox using the REAL root price_reader on a fixture copy of the root. Sandbox only: no SDK writes,
no quote/pay/sign, no production files touched."""
import asyncio
import copy
import hashlib
import json
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import sell_phase as sp  # noqa: E402

COPY = ['price_reader.py', 'adaptive_price_bounds.json', 'adaptive_price_proposal.json', 'price_snapshot.py',
        'price_snapshot_child.py', 'frozen/adaptive_price_refresh@4.logic.py',
        'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json']
PROTECTED = COPY + ['card.json', 'customer_desk.py', 'market_runtime.py', 'recurring_trade_runtime.py']


def _hashes():
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in PROTECTED}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = _hashes()
        cls.tmp = tempfile.mkdtemp(prefix='sell_phase_')
        cls.root = Path(cls.tmp)
        for f in COPY:
            (cls.root / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / f, cls.root / f)
        cls.prop = json.loads((cls.root / 'adaptive_price_proposal.json').read_text(encoding='utf-8'))
        cls.bounds = json.loads((cls.root / 'adaptive_price_bounds.json').read_text(encoding='utf-8'))
        cls.now = cls.prop['generated_at'] + 30          # inside the proposal's own validity window
        cls.reader = sp.native_reader(cls.root)
        mode, prices = cls.reader[0](str(cls.root), cls.now, None)
        assert mode == 'active' and prices, (mode, prices)
        cls.prices = prices
        cls.skus = sorted(prices)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        assert _hashes() == cls.before, 'production files changed'

    def unit(self, sku, **over):
        b, e = self.bounds['skus'][sku], self.prop['prices'][sku]
        x = self.now + 86400 if b['kind'] == 'food' else None
        cert = {'unit': b['unit'], 'sku': sku, 'grade': e['grade'], 'kind': b['kind'], 'expires_at': x}
        u = {'sku': sku, 'unit': b['unit'], 'grade': e['grade'], 'kind': b['kind'], 'expires_at': x,
             'cert': {'cert': cert, 'sig': '0xsig'}}
        u.update(over)
        return u

    def snap(self, *units):
        return {'fetched_at': self.now, 'units': list(units) or [self.unit(s) for s in self.skus]}

    def approval(self, **over):
        a = sp.approval_template(self.root, self.now)
        a.update(approved=True, parent_accepted_sell_phase=True, owner_message_id='1', skus=list(self.skus),
                 expires_at=self.now + 3600)
        a.update(over)
        return a

    def admit(self, a=None, s=None, **kw):
        return sp.admit(self.root, a or self.approval(), s or self.snap(), self.now, reader=self.reader, **kw)


class Admission(Base):
    def test_positive_real_reader(self):
        r = self.admit()
        self.assertTrue(r['active'], r)
        self.assertEqual({k: v['price'] for k, v in r['admitted'].items()}, self.prices)
        for v in r['admitted'].values():
            self.assertGreaterEqual(v['price'], v['floor'])
        self.assertFalse(r['acquisitions_allowed'])
        self.assertEqual(r['spend_wei'], 0)

    def test_template_is_inactive(self):
        r = sp.admit(self.root, sp.approval_template(self.root, self.now), self.snap(), self.now, reader=self.reader)
        self.assertFalse(r['active'])
        self.assertIn('not_parent_accepted', r['problems'])
        self.assertIn('skus', r['problems'])

    def test_maintenance_without_approval(self):
        for a in ({}, None, {'approved': True}):
            self.assertFalse(sp.admit(self.root, a, self.snap(), self.now, reader=self.reader)['active'])

    def test_nonce_reuse_and_persistence(self):
        a = self.approval()
        led = sp.NonceLedger(self.root / 'nonces.json')
        led.consume(a['nonce'])
        self.assertIn('nonce_reused', self.admit(a, consumed=led.consumed())['problems'])
        self.assertIn('nonce_reused', self.admit(a, consumed=sp.NonceLedger(led.path).consumed())['problems'])
        with self.assertRaises(sp.Refuse):
            led.consume(a['nonce'])
        (self.root / 'nonces.json.tmp').write_text('{"consumed": [', encoding='utf-8')  # crash leftover
        self.assertEqual(led.consumed(), {a['nonce']})
        led.path.write_text('garbage', encoding='utf-8')
        with self.assertRaises(ValueError):
            led.consumed()

    def test_nonce_malformed(self):
        self.assertIn('nonce_malformed', self.admit(self.approval(nonce='abc'))['problems'])

    def test_window(self):
        self.assertTrue(self.admit(self.approval(expires_at=self.now - 1))['problems'])
        self.assertTrue(self.admit(self.approval(expires_at=self.now + sp.MAX_WINDOW + 3600))['problems'])

    def test_budget_and_acquisition_stay_closed(self):
        self.assertIn('budget_spend_must_be_zero', self.admit(self.approval(spend_wei=1))['problems'])
        self.assertIn('acquisitions_must_stay_denied', self.admit(self.approval(acquisitions_allowed=True))['problems'])

    def test_pins_stale_requires_rebind(self):
        a = self.approval()
        a['pins'] = dict(a['pins'], **{'price_reader.py': '0' * 64})
        self.assertIn('source_pins_stale_parent_rebind_required', self.admit(a)['problems'])

    def test_unit_negatives(self):
        s = self.skus[0]
        cases = {
            'cert_missing': self.unit(s, cert=None),
            'cert_binding_mismatch': self.unit(s, cert={'cert': dict(self.unit(s)['cert']['cert'], unit='u-x'), 'sig': 's'}),
            'grade_changed_since_cert': self.unit(s, grade={'A': 'B', 'B': 'C', 'C': 'A'}[self.unit(s)['grade']]),
            'grade_rejected': self.unit(s, grade='D'),
            'unit_mismatch_registry': self.unit(s, unit='u-other'),
            'cost_mismatch': self.unit(s, cost=10 ** 9),
        }
        for want, u in cases.items():
            r = self.admit(self.approval(skus=[s]), self.snap(u))
            self.assertEqual(r['refused'].get(s), want, (want, r))
            self.assertFalse(r['active'])

    def test_expiry(self):
        food = [s for s in self.bounds['skus'] if self.bounds['skus'][s]['kind'] == 'food' and s in self.prices]
        goods = [s for s in self.skus if self.bounds['skus'][s]['kind'] == 'goods']
        for s in food:
            u = self.unit(s, expires_at=self.now - 1)
            u['cert']['cert']['expires_at'] = self.now - 1
            self.assertEqual(self.admit(self.approval(skus=[s]), self.snap(u))['refused'][s], 'expired')
        for s in goods:
            u = self.unit(s, expires_at=self.now + 10)
            self.assertEqual(self.admit(self.approval(skus=[s]), self.snap(u))['refused'][s], 'expiry_mismatch')
        self.assertTrue(food or goods)

    def test_below_cost_and_stale_reader(self):
        s = self.skus[0]
        low = (lambda r, n, g: ('active', {s: 1}), self.reader[1])
        r = sp.admit(self.root, self.approval(skus=[s]), self.snap(), self.now, reader=low)
        self.assertTrue(r['refused'][s].startswith('below_cost'))
        later = self.now + 7200   # real reader: proposal older than max_policy_age -> no price
        a = self.approval(issued_at=later, expires_at=later + 60)
        r = sp.admit(self.root, a, dict(self.snap(), fetched_at=later), later, reader=self.reader)
        self.assertEqual(set(r['refused'].values()), {'no_validated_reader_price'})

    def test_sku_not_in_registry_and_missing_unit(self):
        r = self.admit(self.approval(skus=['Gdeadbeef']))
        self.assertEqual(r['refused']['Gdeadbeef'], 'not_in_cost_registry')
        s = self.skus[0]
        r = self.admit(self.approval(skus=[s]), self.snap(self.unit(self.skus[-1])) if len(self.skus) > 1 else
                       {'fetched_at': self.now, 'units': []})
        self.assertEqual(r['refused'][s], 'unit_not_in_inventory')

    def test_snapshot_stale(self):
        r = self.admit(s=dict(self.snap(), fetched_at=self.now - 3600))
        self.assertFalse(r['active'])

    def test_card_drift_dropped(self):
        adm = self.admit()['admitted']
        s = self.skus[0]
        card = {'name': 'x', 'maintenance': True, 'products': [
            {'sku': s, 'unit': adm[s]['unit'], 'price': adm[s]['price'] + 2000},
            {'sku': 'G02f9f99c', 'price': 14500}]}
        c, dropped = sp.filter_card(card, adm)
        self.assertIsNone(c)
        self.assertTrue(dropped[s].startswith('price_drift'))

    def test_real_checkout_registry_drift_reproduced(self):
        """Defect repro: the real checkout registry price_credits disagree with the native reader; only exact
        matches may be published."""
        reg = json.loads((ROOT / 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json')
                         .read_text(encoding='utf-8'))['checkout_registry']
        adm = self.admit(self.approval(skus=sorted(set(reg) & set(self.bounds['skus']))))['admitted']
        card = {'products': [{'sku': k, 'unit': self.bounds['skus'][k]['unit'], 'price': v['price_credits']}
                             for k, v in reg.items()]}
        c, dropped = sp.filter_card(card, adm)
        drift = {k for k, v in reg.items() if k in adm and v['price_credits'] != adm[k]['price']}
        self.assertTrue(drift, 'expected registry/reader drift in real files')
        self.assertEqual(set(dropped), drift)
        self.assertEqual({p['sku'] for p in (c or {}).get('products', [])},
                         {k for k in adm if reg.get(k, {}).get('price_credits') == adm[k]['price']})

    def test_post_allowed(self):
        adm = self.admit()['admitted']
        s = self.skus[0]
        ok = json.dumps({'method': 'message/send', 'params': {'sku': s}}).encode()
        self.assertTrue(sp.post_allowed(ok, adm))
        for bad in ({'method': 'supply/restock', 'params': {'sku': s}}, {'params': {'sku': 'G02f9f99c'}},
                    {'method': 'message/send'}, {'op': 'pay', 'sku': s}):
            self.assertFalse(sp.post_allowed(json.dumps(bad).encode(), adm), bad)
        self.assertFalse(sp.post_allowed(b'not json', adm))
        self.assertFalse(sp.post_allowed(ok, {}))


class HttpSandbox(Base):
    """Real uvicorn server + httpx client. The inner app stands in for agent_app (no JWT/SDK signing)."""

    def _serve(self, gate):
        import uvicorn
        hits = []
        adm = self.admit()['admitted']
        card = {'name': 'sandbox', 'maintenance': False, 'products': [
            {'sku': k, 'unit': v['unit'], 'price': v['price']} for k, v in adm.items()] +
            [{'sku': 'G02f9f99c', 'unit': 'u-e5500db82f4b', 'price': 14500}]}

        async def inner(scope, receive, send):
            if scope['type'] == 'lifespan':
                while True:
                    m = await receive()
                    if m['type'] == 'lifespan.startup':
                        await send({'type': 'lifespan.startup.complete'})
                    elif m['type'] == 'lifespan.shutdown':
                        await send({'type': 'lifespan.shutdown.complete'})
                        return
            body = b''
            if scope['method'] == 'POST':
                body = (await receive()).get('body', b'')
                hits.append(json.loads(body))
                out = {'jsonrpc': '2.0', 'result': {'sandbox_echo': True}}
            else:
                out = card
            raw = json.dumps(out).encode()
            await send({'type': 'http.response.start', 'status': 200,
                        'headers': [[b'content-type', b'application/json']]})
            await send({'type': 'http.response.body', 'body': raw})

        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
        s.close()
        server = uvicorn.Server(uvicorn.Config(sp.sell_phase_app(inner, gate), host='127.0.0.1', port=port,
                                               log_level='warning'))
        th = threading.Thread(target=server.run, daemon=True)
        th.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        self.addCleanup(lambda: (setattr(server, 'should_exit', True), th.join(5)))
        return f'http://127.0.0.1:{port}', hits, adm

    def test_closed_gate_is_maintenance(self):
        import httpx
        url, hits, adm = self._serve(lambda: self.admit(self.approval(approved=False))['admitted'])
        c = httpx.get(url + sp.hm.CARD_PATH).json()
        self.assertEqual((c['products'], c['available']), ([], False))
        r = httpx.post(url + '/', json={'method': 'message/send', 'params': {'sku': self.skus[0]}})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(hits, [])

    def test_open_gate_sells_only_admitted(self):
        import httpx
        url, hits, adm = self._serve(lambda: self.admit()['admitted'])
        c = httpx.get(url + sp.hm.CARD_PATH).json()
        self.assertEqual({p['sku']: p['price'] for p in c['products']}, {k: v['price'] for k, v in adm.items()})
        self.assertTrue(c['available'])
        s = self.skus[0]
        self.assertEqual(httpx.post(url + '/', json={'method': 'message/send', 'params': {'sku': s}}).status_code, 200)
        for bad in ({'method': 'supply/restock', 'params': {'sku': s}}, {'params': {'sku': 'G02f9f99c'}}):
            self.assertEqual(httpx.post(url + '/', json=bad).status_code, 503)
        self.assertEqual(hits, [{'method': 'message/send', 'params': {'sku': s}}])

    def test_gate_exception_closes(self):
        import httpx
        url, hits, _ = self._serve(lambda: 1 / 0)
        self.assertEqual(httpx.get(url + sp.hm.CARD_PATH).json()['products'], [])
        self.assertEqual(httpx.post(url + '/', json={'params': {'sku': self.skus[0]}}).status_code, 503)


if __name__ == '__main__':
    unittest.main(verbosity=2)
