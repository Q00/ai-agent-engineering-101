def test(run, kit):
    r=run({'text':'안녕하세요'},kit)
    assert r.get('state')=='completed'
    assert not r.get('defer',False)
