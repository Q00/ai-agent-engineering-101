def test(run, kit):
    r = run({'_src': ['_aug(args', 'fq = _ord(fq, have)', 'n = _cap(s, n, have, rt)', '_cg(qu, x, s)', '_fit(fbud', "_RQ.get(s, 0) < 2", '_GK.__setitem__', 'def _hf(']}, kit)
    assert r.get('r') is True, r
    r = run({'_t': {'f': '_cap', 'a': ['Gab7c8b3d', 10, {'Gab7c8b3d': 2}]}}, kit)
    assert r['r'] <= 6, r
    r = run({'_t': {'f': '_cap', 'a': ['Gab7c8b3d', 4, {'Gab7c8b3d': 8}]}}, kit)
    assert r['r'] <= 0, r
    r = run({'_t': {'f': '_hf', 'a': ['G35745411', {'G35745411': 7}, {'G35745411': 13}]}}, kit)
    assert r['r'] is True, r
    r = run({'_t': {'f': '_hf', 'a': ['G35745411', {'G35745411': 6}, {'G35745411': 13}]}}, kit)
    assert r['r'] is False, r
    r = run({'_t': {'f': '_cg', 'a': [[{'grade': 'C'}], {}, 'G35745411']}}, kit)
    assert r['r'] == 'gradeC', r
