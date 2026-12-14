def test(run, kit):
    life = run.__globals__['life']
    now = 1000000.0
    h = lambda x: now + x * 3600
    g = [{'grade': 'B', 'expires_at': h(40)}, {'grade': 'B', 'expires_at': h(30.9)}, {'grade': 'C', 'expires_at': h(5.9)}]
    s = life(g, now)
    assert 'B등급 2개 소비기한 30시간 남음(가장 짧은 것)' in s, s
    assert 'C등급 1개 소비기한 5시간 남음' in s, s
    assert life([{'grade': 'A'}], now) == 'A등급 1개 장기보관'
    r = run({}, kit)
    assert r['written'] is False and r['lines'] >= 0
