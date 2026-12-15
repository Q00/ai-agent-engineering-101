def test(run, kit):
    r = run({'_src': ['fq = _ord(fq, have)', '_cap(s, n, have, rt)', '_cg(qu, x, s)']}, kit)
    assert r.get('r') is True, r
    r = run({'_src': ['_rl()']}, kit)
    assert r.get('r') is False, r
    r = run({'_t': {'f': '_cg', 'a': [[{'grade': 'A'}, {'grade': 'C'}], {}, 'Gab7c8b3d']}}, kit)
    assert r['r'] == 'gradeC', r
    r = run({'_t': {'f': '_cg', 'a': [[{'grade': 'A'}, {'grade': 'B'}], {}, 'Gab7c8b3d']}}, kit)
    assert r['r'] is None, r
    r = run({'_t': {'f': '_cap', 'a': ['G11a4a7fe', 4, {}, 3]}}, kit)
    assert r['r'] == 0, r
    r = run({'_t': {'f': '_rq', 'a': ['Gab7c8b3d', 4]}}, kit)
    assert list(r['r']) == [2, 2], r
