def test(run,kit):
    r=run({},kit)
    assert r['ok']
    assert 'Gab7c8b3d' in r['card']['description']
    assert 'B등급 12,900' in r['card']['description']
    assert '현재 재고 1개' in r['card']['description']
    assert len(r['card']['skills'])==1
