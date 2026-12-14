def test(run,kit):
    r=run({},kit)
    assert r['ok']
    assert 'Gab7c8b3d' in r['card']['description']
    assert 'A등급 12,900' in r['card']['description']
    assert len(r['card']['skills'])==1
