import time, json, base64
def test(run, kit):
    g = run.__globals__
    now = time.time()
    mk = lambda i, sku, s, e, gr='A': {'u': {'unit': i, 'sku': sku, 'supplied_at': now - s, 'expires_at': now + e, 'grade': gr}, 'q': {'grade': gr}}
    ops = [mk('x1', 'S', 10, 90), mk('x2', 'S', 60, 40), mk('x3', 'S', 80, 20), mk('y', 'T', 10, 10)]
    ids = lambda L: [o['u']['unit'] for o in L]
    assert ids(g['pe_fresh'](ops, 'normal', .3, now)) == ['x1', 'x2', 'x3', 'y']
    assert ids(g['pe_fresh'](ops, 'picky', .3, now))[0] == 'x1'
    assert ids(g['pe_fresh'](ops, 'loose', .3, now))[:2] == ['x2', 'x1']
    assert ids(g['pe_fresh'](ops, 'any', .95, now))[0] == 'x1'
    assert ids(g['pe_fresh'](ops, 'loose', None, now))[0] == 'x2'
    on = next(n for n in ('손님%d' % i for i in range(40)) if g['pe_arm'](n) == 'on')
    off = next(n for n in ('손님%d' % i for i in range(40)) if g['pe_arm'](n) == 'off')
    pl = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    def bflow(a, kit, ns):
        u = ns['m_rank'](list(ops))[0]['u']['unit']
        return {'reply': 'r', 'data': {'checkout_jwt': 'h.' + pl({'unit': u}) + '.s'}, 'state': 'completed'}
    ns = {'st_params': lambda: {}, 'm_rank': lambda o, *x, **k: o}
    us = [o['u'] for o in ops]
    r = g['pe_apply']({'claimed_from': on, 'text': '사과', '_pe': {'fresh': 'loose', 'fresh_min': .3}, '_units': us}, kit, ns, bflow)
    assert g['PE_LAST']['fresh'] == 'loose' and g['PE_LAST']['life'] == 0.4, g['PE_LAST']
    r = g['pe_apply']({'claimed_from': off, 'text': '사과', '_pe': {'fresh': 'loose', 'fresh_min': .3}, '_units': us}, kit, ns, bflow)
    assert g['PE_LAST']['arm'] == 'off' and g['PE_LAST']['life'] == 0.9, g['PE_LAST']
    assert ns['m_rank'](ops) == ops and r['reply'] == 'r'
    assert g['pe_size']('계란 20구') < g['pe_size']('계란 40구')
