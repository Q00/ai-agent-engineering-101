def test(run, kit):
    g = run.__globals__
    cw = 10**15
    class R:
        def __init__(s, code, body): s.status_code = code; s._b = body
        def json(s): return s._b
    class FH:
        def __init__(s, restock, inv, q, second):
            s.restock = restock; s.inv = inv; s.q = q; s.second = second
        def get(s, url, **kw):
            if url.endswith('/api/restock'): return R(200, s.restock)
            if url.endswith('/api/inventory'): return R(200, {'units': s.inv})
            if url.endswith('/api/chain'): return R(200, {'market_address': '0xMKT', 'credit_wei': cw})
            raise Exception('unexpected get')
        def post(s, url, headers=None, json=None, timeout=None):
            if json and 'tx_hash' in json: return R(s.second, {'ok': s.second == 200})
            return R(402, s.q)
    class K:
        market = 'https://market.ourolabs.ai'
        def __init__(s, fail=False): s.pays = []; s.fail = fail
        def token(s, role): return 'T'
        def pay(s, to, wei, data, role='buyer'):
            if s.fail: raise RuntimeError('pay down')
            s.pays.append((to, wei)); return '0x' + '0' * 64
    def scen(open_=True, cost=6000, total=6000, to='0xMKT', wei=None, exp_h=40, kind='food', inv=None, spent=0, second=200, fail=False):
        import time as _t
        now = _t.time()
        w = total * cw if wei is None else wei
        q = {'quote': 'Q1', 'total': total, 'units': [{'kind': kind, 'cost': cost, 'expires_at': now + exp_h * 3600, 'sku': 'G0011e806'}], 'pay': {'to': to, 'wei': w, 'data': '0x'}}
        g['httpx'] = FH({'open': open_, 'opens_at': 1, 'closes_at': now + 600}, inv or [], q, second)
        g['_load'] = lambda p, d: ({'targets': [{'sku': 'G0011e806', 'target': 1, 'max_unit_cost': 14000}]} if p == 'stock_plan.json' else ({'1': {'spent': spent, 'bought': []}} if p == 'restock_log.json' else d))
        g['_save'] = lambda p, o: None
        k = K(fail)
        r = run({}, k)
        return r, k
    r, k = scen()
    assert len(k.pays) == 1 and k.pays[0][1] == 6000 * cw and len(r.get('bought', [])) == 1
    r, k = scen(kind='bogus'); assert len(k.pays) == 0
    r, k = scen(cost=20000); assert len(k.pays) == 0
    r, k = scen(exp_h=11); assert len(k.pays) == 0
    r, k = scen(to='0xOTHER'); assert len(k.pays) == 0
    r, k = scen(wei=6000 * cw + 1); assert len(k.pays) == 0
    r, k = scen(spent=95000); assert len(k.pays) == 0
    r, k = scen(cost=3000, total=3000, inv=[{'kind': 'food', 'cost': 398000, 'expires_at': 9999999999, 'sku': 'X'}]); assert len(k.pays) == 0
    r, k = scen(open_=False); assert len(k.pays) == 0 and r.get('status') == 'closed'
    r, k = scen(fail=True); assert len(k.pays) == 0 and r.get('status') == 'stopped'
    r, k = scen(second=500); assert len(k.pays) == 1 and r.get('status') == 'stopped'
    v = kit.pay('0x000000000000000000000000000000000000dEaD', 0, '0x', role='shop')
    assert isinstance(v, str) and len(v) == 66
