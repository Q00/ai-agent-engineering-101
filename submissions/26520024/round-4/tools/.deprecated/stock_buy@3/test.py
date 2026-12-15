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
                return R(402, {'quote': 'q-' + body['sku'], 'credits': 1000 * body['qty'], 'pay': {'to': '0x' + 'ab' * 20, 'wei': '123', 'data': '0xdead'}})
            if body.get('quote') == 'old-exp':
                return R(404, {'error': 'no such quote, or it has expired'})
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
