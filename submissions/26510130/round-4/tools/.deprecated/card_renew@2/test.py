def test(run,kit):
    r=run({},kit)
    assert r['ok']
    assert '냉장고' in r['card']['description']
    assert any(s['id']=='appliances' for s in r['card']['skills'])
