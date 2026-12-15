import json


def test(run, kit):
    g = run.__globals__
    clock = [1000.0]
    g['_mono'] = lambda: clock[0]

    def sl(s):
        clock[0] += max(0, s)
    g['_sleep'] = sl
    store = {'pay': {'quotes': {'old-conf': {'confirmed': True, 'tx_hash': '0x1', 'sku': 'G00000001'}, 'old-exp': {'confirmed': False, 'tx_hash': '0x2', 'sku': 'G00000002', 'qty': 1, 'credits': 500}}}, 'prices': {}}
    cp = lambda x: json.loads(json.dumps(x))
    g['load_payments'] = lambda: cp(store['pay'])
    g['save_payments'] = lambda d: store.__setitem__('pay', cp(d))
    g['load_prices'] = lambda: cp(store['prices'])
    g['save_prices'] = lambda d: store.__setitem__('prices', cp(d))
    g['load_plan'] = lambda: []
    calls = []
    inv, qn = [], {}

    class R:
        def __init__(self, st, body):
            self.status_code = st
            self._b = body
            self.text = json.dumps(body)
            self.headers = {}

        def json(self):
            return self._b

    def mnow():
        return int(5000 + (clock[0] - 1000))

    class FH:
        @staticmethod
        def get(url, **kw):
            calls.append(('GET', url, None, clock[0]))
            clock[0] += 0.05
            if url.endswith('/api/restock'):
                n = mnow()
                return R(200, {'now': n, 'next_open': 5002, 'closes_at': 5182, 'open': 5002 <= n < 5182})
            if url.endswith('/api/inventory'):
                return R(200, {'units': list(inv)})
            return R(404, {})

        @staticmethod
        def post(url, **kw):
            body = kw.get('json') or {}
            calls.append(('POST', url, body, clock[0]))
            clock[0] += 0.05
            n = mnow()
            if 'sku' in body:
                if not (5002 <= n < 5182):
                    return R(409, {'error': 'restock window closed'})
                qn['q-' + body['sku']] = body['qty']
                return R(402, {'quote': 'q-' + body['sku'], 'credits': 1000 * body['qty'], 'pay': {'to': '0x' + 'ab' * 20, 'wei': '123', 'data': '0xdead'}})
            if body.get('quote') == 'old-exp':
                return R(404, {'error': 'no such quote, or it has expired'})
            qq = body.get('quote', '')
            for i in range(qn.pop(qq, 0)):
                inv.append({'id': 'u-%s-%d' % (qq, len(inv)), 'sku': qq[2:], 'grade': 'A'})
            return R(200, {'ok': True})
    g['httpx'] = FH
    res = run({'plan': [{'sku': 'G0000000a', 'qty': 2}, {'sku': 'G0000000b', 'qty': 1}]}, kit)
    assert res['ok'] is True, res
    assert len(json.dumps(res, ensure_ascii=False)) < 1500
    assert [b['sku'] for b in res['bought']] == ['G0000000a', 'G0000000b'], res
    assert res['spent'] == 3000, res
    qp = [c for c in calls if c[0] == 'POST' and 'sku' in c[2]]
    assert qp[0][3] - 1002 <= 3, qp
    assert qp[1][3] - qp[0][3] >= 10, qp
    assert res['seconds_from_open_to_first_quote'] is not None and res['seconds_from_open_to_first_quote'] <= 3
    first_confirm = min(c[3] for c in calls if c[0] == 'POST' and 'quote' in c[2])
    assert first_confirm > qp[-1][3], 'buy first'
    cf = [c for c in calls if c[0] == 'POST' and 'quote' in c[2]]
    assert all(set(c[2].keys()) == {'quote', 'tx_hash'} for c in cf)
    assert not any(c[2]['quote'] == 'old-conf' for c in cf)
    q = store['pay']['quotes']
    assert q['old-exp']['status'] == 'expired'
    assert q['q-G0000000a']['status'] == 'confirmed'
    assert q['old-conf']['status'] == 'confirmed'
    pa = store['prices']['G0000000a']
    assert isinstance(pa['floor'], int) and pa['ask'] >= pa['floor'] > 500
    res2 = run({'plan': []}, kit)
    assert res2['ok'] is True
    n_exp = sum(1 for c in calls if c[0] == 'POST' and c[2].get('quote') == 'old-exp')
    assert n_exp == 1, n_exp
    assert not any(c[0] == 'POST' and c[2].get('quote') == 'q-G0000000a' and c[3] > qp[-1][3] + 60 for c in calls)
    assert all(b['units_received'] == b['qty_paid'] for b in res['bought']), res
    t_not_reached(run, kit)
    t_shortfall(run, kit)
    t_market_now(run, kit)


class _R:
    def __init__(self, st, body, headers=None):
        self.status_code = st
        self._b = body
        self.text = json.dumps(body)
        self.headers = headers or {}

    def json(self):
        return self._b


def _base(g):
    clock = [1000.0]
    g['_mono'] = lambda: clock[0]
    g['_sleep'] = lambda s: clock.__setitem__(0, clock[0] + max(0, s))
    st = {'pay': {}, 'prices': {}}
    cp = lambda x: json.loads(json.dumps(x))
    g['load_payments'] = lambda: cp(st['pay'])
    g['save_payments'] = lambda d: st.__setitem__('pay', cp(d))
    g['load_prices'] = lambda: cp(st['prices'])
    g['save_prices'] = lambda d: st.__setitem__('prices', cp(d))
    g['load_plan'] = lambda: []
    return clock


def _fake(clock, calls, restock, per_confirm):
    inv, qn = [], {}

    class FH:
        @staticmethod
        def get(url, **kw):
            calls.append(('GET', url))
            clock[0] += 0.05
            if url.endswith('/api/restock'):
                return restock(clock)
            return _R(200, {'units': list(inv)})

        @staticmethod
        def post(url, **kw):
            b = kw.get('json') or {}
            calls.append(('POST', url, b))
            clock[0] += 0.05
            if 'sku' in b:
                qn['q-' + b['sku']] = b['qty']
                return _R(402, {'quote': 'q-' + b['sku'], 'credits': 1000 * b['qty'], 'pay': {'to': '0x' + 'ab' * 20, 'wei': '1', 'data': '0x'}})
            q = b.get('quote', '')
            n = per_confirm(qn.pop(q, 0))
            for i in range(n):
                inv.append({'id': 'u%d' % len(inv), 'sku': q[2:], 'grade': 'B'})
            return _R(200, {'ok': True})
    return FH


def t_not_reached(run, kit):
    g = run.__globals__
    clock = _base(g)
    calls = []
    g['httpx'] = _fake(clock, calls, lambda c: _R(200, {'now': 5000, 'open': False, 'next_open': 9000, 'closes_at': 9180}), lambda q: q)
    res = run({'plan': [{'sku': 'G1', 'qty': 1}], 'wait_for_open': 30}, kit)
    assert res['not_reached'] == ['G1'] and res['bought'] == [], res
    assert not any(c[0] == 'POST' for c in calls), calls
    calls2 = []
    g['httpx'] = _fake(clock, calls2, lambda c: _R(200, {'now': int(5000 + c[0] - 1000), 'open': False, 'next_open': int(5010 + c[0] - 1000)}), lambda q: q)
    res = run({'plan': [{'sku': 'G1', 'qty': 1}], 'wait_for_open': 30}, kit)
    assert res['not_reached'] == ['G1'], res
    assert not any(c[0] == 'POST' for c in calls2), calls2


def t_shortfall(run, kit):
    g = run.__globals__
    clock = _base(g)
    calls = []
    op = lambda c: _R(200, {'now': 5100, 'open': True, 'opens_at': 5002, 'closes_at': 5182})
    g['httpx'] = _fake(clock, calls, op, lambda q: max(0, q - 1))
    res = run({'plan': [{'sku': 'G1', 'qty': 2}]}, kit)
    assert res['ok'] is False, res
    lot = res['bought'][0]
    assert lot['qty_paid'] == 2 and lot['units_received'] == 1 and len(lot['unit_ids']) == 1 and lot['cost'] == 2000, lot
    sf = [e for e in res['errors'] if isinstance(e, dict)]
    assert sf and sf[0]['sku'] == 'G1' and sf[0]['shortfall'] == 1 and isinstance(sf[0]['tx_hash'], str), res
    clock = _base(g)
    calls = []
    g['httpx'] = _fake(clock, calls, op, lambda q: q)
    res = run({'plan': [{'sku': 'G2', 'qty': 2, 'cap': 500}]}, kit)
    assert res['bought'] == [] and 'G2' in res['not_reached'], res
    assert not any(c[0] == 'POST' and 'quote' in c[2] for c in calls), calls


def t_market_now(run, kit):
    g = run.__globals__
    old_time = g['time']

    class BadTime:
        def time(self):
            raise AssertionError('local clock used')
    g['time'] = BadTime()
    try:
        clock = _base(g)
        calls = []
        hd = {'date': email.utils.formatdate(5100, usegmt=True)}
        g['httpx'] = _fake(clock, calls, lambda c: _R(200, {'opens_at': 5002, 'closes_at': 5182}, hd), lambda q: q)
        res = run({'plan': [{'sku': 'G3', 'qty': 1}]}, kit)
        assert res['window']['now'] == 5100 and res['window']['now_source'] == 'date_header', res
        assert any(c[0] == 'POST' and 'sku' in c[2] for c in calls), calls
        assert res['ok'] is True and res['bought'][0]['units_received'] == 1, res
    finally:
        g['time'] = old_time


import email.utils
