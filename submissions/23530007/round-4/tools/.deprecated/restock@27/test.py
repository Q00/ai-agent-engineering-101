def test(run, kit):
    r = run({'_src': ['bad = _cg(qu, x, s) or bad', "bad = 'fbud'; k = _fit(", '_RQ[s] = _RQ.get(s, 0) + 1']}, kit)
    assert r['r'] is True, r
    r = run({'_src': ['_mg(qu']}, kit)
    assert r['r'] is False, r
    r = run({'_t': {'f': '_cg', 'a': [[{'grade': 'A'}, {'grade': 'C'}], {}, 'X']}}, kit)
    assert r['r'] == 'gradeC', r
    r = run({'_t': {'f': '_cg', 'a': [[{'grade': 'A'}], {}, 'X']}}, kit)
    assert r['r'] is None, r
    r = run({'_t': {'f': '_fit', 'a': [250, 300, 3]}}, kit)
    assert r['r'] == 2, r
    r = run({'_t': {'f': '_fit', 'a': [50, 300, 3]}}, kit)
    assert r['r'] == 0, r
