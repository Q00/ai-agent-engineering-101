def test(run,kit):
    for q in ['세탁세제','샴푸']:
        r=run({'text':q},kit)
        assert 'checkout_jwt' not in r.get('data',{})
        assert q in r.get('reply','') and '없습니다' in r.get('reply','')
    r=run({'text':'생수'},kit)
    if 'checkout_jwt' in r.get('data',{}): assert '생수' in r.get('reply','')
    else: assert '생수' in r.get('reply','') and '없습니다' in r.get('reply','')
    r=run({'text':'주방세제 수세미 세탁세제'},kit)
    assert 'checkout_jwt' not in r.get('data',{})
