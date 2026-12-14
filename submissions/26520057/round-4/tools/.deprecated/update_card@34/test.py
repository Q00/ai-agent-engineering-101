def test(run, kit):
    life = run.__globals__['life']
    now = 1000000.0
    h = lambda x: now + x * 3600
    g = [{'grade': 'B', 'expires_at': h(40)}, {'grade': 'B', 'expires_at': h(30.9)}, {'grade': 'C', 'expires_at': h(5.9)}]
    s = life(g, now)
    assert 'B2 기한30h~' in s, s   # shortest shelf life per grade, never the best unit's
    assert 'C1 기한5h' in s, s
    assert life([{'grade': 'A'}], now) == 'A1'
    r = run({}, kit)
    assert r['written'] is False and r['lines'] >= 0
