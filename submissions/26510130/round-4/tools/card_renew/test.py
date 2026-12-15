def test(run,kit):
    r=run({},kit)
    assert r['ok']
    assert '원가 처분 약 39.6만' in r['card']['description']
    assert '약 13.7만' in r['card']['description']
    assert '약 10.6만' in r['card']['description']
    assert len(r['card']['skills'])==5
