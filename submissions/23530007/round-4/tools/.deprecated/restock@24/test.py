import json, time
def test(run, kit):
    p = json.load(open('ops/params.json', encoding='utf-8'))
    t = p.get('depth', {}).get('targets', {})
    qm = int((p.get('plan', {}) or {}).get('qty_max', 4))
    ks = [k for k in t if int(t[k]) >= 4 and k not in ('G159be1f8', 'G045659e8', 'G0d8316fb')]
    assert ks, t
    now = time.time(); sh = 96
    B = {'grade': 'B', 'expires_at': now + 0.6 * sh * 3600}
    C = {'grade': 'B', 'expires_at': now + 0.3 * sh * 3600}
    fx = {'kind': 'food', 'shelf_hours': sh}
    cg = lambda qu, x=fx, s='Gzzzz0000': run({'_t': {'f': '_cg', 'a': [qu, x, s]}}, kit)['r']
    assert cg([B, C, B, B]) is None
    assert cg([B, C, C, B]) == 'gradeC'
    assert cg([C, B]) == 'gradeC'
    assert cg([C, C, B], {'kind': 'food', 'shelf_hours': 720}, 'G0746760c') is None
    assert cg([C, C], {'kind': 'food'}) is None
    assert cg([{'grade': 'C'}, {'grade': 'B'}]) == 'gradeC'
    assert run({'_t': {'f': '_cap', 'a': [ks[0], 12, {}, 3]}}, kit)['r'] == min(qm, int(t[ks[0]]))
    assert run({'_src': ["todo.insert(i, [s, 2, rt", "_RQ.get(s, 0) < 2", "_cg(qu, x, s)"]}, kit)['r'] is True
