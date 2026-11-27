def test(run, kit):
    r = run({'_src': ['_aug(args', 'fq = _ord(fq, have)', "nq < _rl()['mc']", "nq >= _rl()['mc'] - len(fl)", 'n = _cap(s, n, have, rt)', '_cg(qu, x, s)', '_rq(s, n)', '_GK.__setitem__']}, kit)
    assert r.get('r') is True, r
    assert run({'_t': {'f': '_cap', 'a': ['Gab7c8b3d', 10, {'Gab7c8b3d': 2}]}}, kit)['r'] <= 4
    assert run({'_t': {'f': '_cap', 'a': ['Gab7c8b3d', 4, {'Gab7c8b3d': 8}]}}, kit)['r'] <= 0
    assert run({'_t': {'f': '_hf', 'a': ['G35745411', {'G35745411': 7}, {'G35745411': 13}]}}, kit)['r'] is True
    A = {'grade': 'A'}; C = {'grade': 'C'}
    assert run({'_t': {'f': '_cg', 'a': [[A, A, A, C], {}, 'Gab7c8b3d']}}, kit)['r'] is None
    assert run({'_t': {'f': '_cg', 'a': [[A, A, C, C], {}, 'Gab7c8b3d']}}, kit)['r'] == 'gradeC'
    assert run({'_t': {'f': '_cg', 'a': [[A, A, A, C], {}, 'G35745411']}}, kit)['r'] == 'gradeC'
    assert run({'_t': {'f': '_cg', 'a': [[A, C], {}, 'G0746760c']}}, kit)['r'] == 'gradeC'
    assert run({'_t': {'f': '_rq', 'a': ['Gab7c8b3d', 4]}}, kit)['r'][0] == 3
    assert run({'_t': {'f': '_rq', 'a': ['Gab7c8b3d', 3]}}, kit)['r'][0] == 4
