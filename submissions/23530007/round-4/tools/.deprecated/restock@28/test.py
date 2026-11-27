def test(run, kit):
    r = run({'_src': ['_mg(qu, lp, s)', '_cg(qu, x, s)', 'ownfast(_aug(', '_cap(s, n, have, rt)'] }, kit)
    assert r.get('r') is True, r
    P = {'price': {'match': {'Gab7c8b3d': {'B': 0.62}}}, 'plan': {'min_unit_margin': 0.06}}
    hi = [{'grade': 'B', 'cost': 5800}, {'grade': 'B', 'cost': 5800}]
    lo = [{'grade': 'B', 'cost': 4500}, {'grade': 'B', 'cost': 4500}]
    assert run({'_t': {'f': '_mg', 'a': [hi, 10000, 'Gab7c8b3d', P]}}, kit)['r'] == 'margin'
    assert run({'_t': {'f': '_mg', 'a': [lo, 10000, 'Gab7c8b3d', P]}}, kit)['r'] is None
    P2 = {'price': {'match': {'Gab7c8b3d': {'*': 0.62}}}}
    assert run({'_t': {'f': '_mg', 'a': [hi, 10000, 'Gab7c8b3d', P2]}}, kit)['r'] == 'margin'
    P3 = {'price': {'market_avg': {'Gab7c8b3d': 6200}}}
    assert run({'_t': {'f': '_mg', 'a': [hi, 10000, 'Gab7c8b3d', P3]}}, kit)['r'] == 'margin'
    mix = [{'grade': 'B', 'cost': 4500}, {'grade': 'B', 'cost': 4500}, {'grade': 'B', 'cost': 5800}]
    assert run({'_t': {'f': '_mg', 'a': [mix, 10000, 'Gab7c8b3d', P]}}, kit)['r'] is None
    assert run({'_t': {'f': '_mg', 'a': [[{'grade': 'A', 'cost': 5800}], 10000, 'X', {}]}}, kit)['r'] is None
    assert run({'_t': {'f': '_cap', 'a': ['G11a4a7fe', 3, {}, 3]}}, kit)['r'] == 0
    assert run({'_t': {'f': '_ord', 'a': [[['G11a4a7fe', 3]], {}]}}, kit)['r'] == []
