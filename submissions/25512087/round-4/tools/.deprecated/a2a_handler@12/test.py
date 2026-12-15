def test(run, kit):
    a=run({'text':'세탁세제'},kit)
    assert 'checkout_jwt' not in a.get('data',{})
    assert '지금 세탁세제은 없습니다' in a.get('reply','') or '지금 세탁세제은 없습니다' in a.get('reply','')
    b=run({'text':'샴푸'},kit)
    assert 'checkout_jwt' not in b.get('data',{})
    assert '지금 샴푸은 없습니다' in b.get('reply','')
    c=run({'text':'생수'},kit)
    assert 'checkout_jwt' in c.get('data',{})
