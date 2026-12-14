def test(run, kit):
    r=run({},kit)
    assert r['ok']
    assert 'policies' in r['card']
