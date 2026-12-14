def test(run,kit):
    r=run({},kit)
    assert r['ok']
    d=r['card']['description']
    assert '크레딧' in d
    assert r['card']['roles']==['shop']
