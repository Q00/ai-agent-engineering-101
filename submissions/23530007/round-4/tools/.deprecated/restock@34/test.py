def test(run, kit):
    r = run({'_src': ['fq = _ord(fq, have)', 'n = _cap(s, n, have, rt)', '_rq(s, n)[1]', 'def _egm']}, kit)
    assert r['r'] is True, r
    a = run({'_t': {'f': '_rq', 'a': ['Gab7c8b3d', 3]}}, kit)['r']
    assert list(a) == [2, 2], a
    b = run({'_t': {'f': '_rq', 'a': ['G0746760c', 3]}}, kit)['r']
    assert list(b)[1] == 0, b
    c = run({'_t': {'f': '_rq', 'a': ['G02f9f99c', 3]}}, kit)['r']
    assert list(c) == [2, 2], c
    o = run({'_t': {'f': '_ord', 'a': [[['Gzz000001', 3], ['G02f9f99c', 3], ['Gab7c8b3d', 3]], {}]}}, kit)['r']
    sk = [x[0] for x in o]
    if 'Gab7c8b3d' in sk:
        assert sk[0] == 'Gab7c8b3d', sk
    if 'G02f9f99c' in sk and 'Gzz000001' in sk:
        assert sk.index('G02f9f99c') < sk.index('Gzz000001'), sk
    m = run({'_t': {'f': '_mr', 'a': ['G159be1f8']}}, kit)['r']
    assert m == 1, m
    cp = run({'_t': {'f': '_cap', 'a': ['Gab7c8b3d', 4, {'Gab7c8b3d': 50}, 3]}}, kit)['r']
    assert cp <= 0, cp
