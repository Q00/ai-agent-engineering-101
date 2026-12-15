def test(run, kit):
    r = run({'_src': ['todo += _more(have, nq)', 'fq = _prio(_ord(fq, have), have)', "nq < _rl()['mc']"]}, kit)
    assert r.get('r') is True, r
    r = run({'_t': {'f': '_prio', 'a': [[['Gzzz00001', 5, 3]], {}]}}, kit)['r']
    assert r[-1][0] == 'Gzzz00001' and len(r) >= 2, r
    assert all(x[1] in (3, 4) for x in r[:-1]), r
    m = run({'_t': {'f': '_more', 'a': [{}, 0]}}, kit)['r']
    assert isinstance(m, list) and all(x[1] in (3, 4) for x in m), m
    assert run({'_t': {'f': '_more', 'a': [{}, 99]}}, kit)['r'] == []
    c = run({'_t': {'f': '_cg', 'a': [[{'grade': 'C'}, {'grade': 'A'}, {'grade': 'A'}], {}, r[0][0]]}}, kit)['r']
    assert c is None, c
    c = run({'_t': {'f': '_cg', 'a': [[{'grade': 'C'}, {'grade': 'C'}, {'grade': 'A'}], {}, r[0][0]]}}, kit)['r']
    assert c == 'gradeC', c
    k = run({'_t': {'f': '_cap', 'a': [r[0][0], 4, {}, 3]}}, kit)['r']
    assert k == 0 or k >= 3, k
    out = run({}, kit)
    assert isinstance(out, dict) and 'error' not in out, out
