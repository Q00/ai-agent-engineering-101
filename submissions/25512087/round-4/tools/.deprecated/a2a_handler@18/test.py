def test(run,kit):
    a=run({'text':'세탁세제'},kit)
    assert 'checkout_jwt' not in a.get('data',{}) and '세탁세제' in a.get('reply','') and '없습니다' in a.get('reply','')
    b=run({'text':'샴푸'},kit)
    assert 'checkout_jwt' not in b.get('data',{}) and '샴푸' in b.get('reply','') and '없습니다' in b.get('reply','')
    c=run({'text':'생수'},kit)
    if 'checkout_jwt' in c.get('data',{}):
        assert '생수' in c.get('reply','')
    else:
        assert '생수' in c.get('reply','') and '없습니다' in c.get('reply','')
