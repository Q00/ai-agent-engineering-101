def test(run, kit):
    g = run.__globals__
    bad = g['bad']
    assert not bad({'category': '식품>김치/반찬/즉석요리>김치', 'name': '포기김치 1kg'})
    assert not bad({'category': '식품>가공식품>즉석조리식품', 'name': '실큰두부 300g'})
    assert bad({'category': '식품>가공식품>즉석밥', 'name': '햇반'})
    assert bad({'category': '식품>축산>돼지고기', 'name': '삼겹살'})
    r = run({'_top': 200}, kit)
    assert 'plan' in r, r
    mk = {x[0]: x[1] for x in r.get('mkt_top10', [])}
    for s in ('G02f9f99c', 'G5c96ee78'):
        if mk.get(s, 0) >= 3:
            assert r['kimchi_tofu'][s] >= 6, (s, r['kimchi_tofu'], r['plan'])
