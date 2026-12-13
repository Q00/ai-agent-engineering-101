def test(run,kit):
    r=run({},kit)
    assert r['ok']
    assert 'G00b8acf0' in r['card']['description']
    assert 'B등급 5,400' in r['card']['description']
    assert '현재 재고 1개' in r['card']['description']
    assert len(r['card']['skills'])==1
