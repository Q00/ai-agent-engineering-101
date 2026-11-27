def test(run, kit):
    assert run({'_src': ['bad = bad or _mg(qu, x, s)', 'def _mg', 'def _cg']}, kit)['r']
    E = 'Gab7c8b3d'; x = {'list_price': 10000}
    pp = {'price': {'match': {E: {'B': 0.62}}}, 'plan': {'min_unit_margin': 0.06}}
    bad = [{'grade': 'B', 'cost': 5800}] * 4
    good = [{'grade': 'B', 'cost': 4500}] * 4
    t = lambda qu, p: run({'_t': {'f': '_mg', 'a': [qu, x, E, p]}}, kit)['r']
    assert t(bad, pp) == 'margin'
    assert t(good, pp) is None
    assert t(bad, {'price': {'market_avg': {E: 6200}}}) == 'margin'
    assert t(bad, {'price': {'match': {E: {'*': 0.6}}}}) == 'margin'
    assert t(bad, {'price': {'match': 0.62}}) == 'margin'
    assert t([bad[0], good[0]], pp) == 'margin'
    assert t([bad[0], good[0], good[0]], pp) is None
    assert t(good, {}) is None
    assert run({'_t': {'f': '_cg', 'a': [[{'grade': 'C'}], {}, E]}}, kit)['r'] == 'gradeC'
