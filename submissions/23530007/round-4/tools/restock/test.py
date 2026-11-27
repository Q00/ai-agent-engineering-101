def test(run, kit):
    r = run({'_t': {'f': '_rq', 'a': ['Gab7c8b3d', 3]}}, kit)
    assert 'error' not in r, r
    assert tuple(r['r']) == (0, 0), r
    r = run({'_t': {'f': '_mr', 'a': ['Gab7c8b3d']}}, kit)
    assert r['r'] == 9, r
    r = run({'_t': {'f': '_fit', 'a': [1000, 3000, 3]}}, kit)
    assert r['r'] == 0, r
    r = run({'_t': {'f': '_cg', 'a': [[{'grade': 'C'}], {}, 'x']}}, kit)
    assert r['r'] == 'gradeC', r
