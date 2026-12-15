def test(run, kit):
    r = run({'_src': ['_mu(P, s)', "nq < _rl()['mc']", '_cap(s, n, have, rt)', '_mg(qu, lp, s)']}, kit)
    assert r.get('r') is True, r
    P = {'plan': {'min_unit_margin': 0.06, 'min_unit_margin_sku': {'G1': 0.0}}, 'price': {'match': {'G1': 0.5, 'G2': 0.5}}}
    qu = [{'grade': 'B', 'cost': 4600}]
    a = run({'_t': {'f': '_mg', 'a': [qu, 10000, 'G1', P]}}, kit)['r']
    b = run({'_t': {'f': '_mg', 'a': [qu, 10000, 'G2', P]}}, kit)['r']
    assert a is None, a
    assert b == 'margin', b
    m = run({'_t': {'f': '_mu', 'a': [P, 'G2']}}, kit)['r']
    assert abs(m - 0.06) < 1e-9, m
    m0 = run({'_t': {'f': '_mu', 'a': [P, 'G1']}}, kit)['r']
    assert m0 == 0.0, m0
    t = run({'_t': {'f': '_cap', 'a': ['G045659e8', 3, {}, 1]}}, kit)['r']
    assert t == 0, t
