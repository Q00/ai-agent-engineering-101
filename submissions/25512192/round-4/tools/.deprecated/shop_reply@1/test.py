def test(run, kit):
    r=run({'text':'키친타올 걸이 있나요?'},kit)
    assert r['state']=='completed'
    assert '4,500' in r['reply']
