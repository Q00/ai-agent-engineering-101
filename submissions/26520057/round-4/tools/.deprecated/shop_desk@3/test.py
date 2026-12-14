def test(run,kit):
    r=run({'text':'생수 G00b8acf0 있나요?','claimed_from':'test'},kit)
    assert r.get('state')=='completed'
    assert '없습니다입니다' not in r.get('reply','')
    assert 'G00b8acf0' in r.get('reply','') or 'checkout_jwt' in r.get('reply','')
