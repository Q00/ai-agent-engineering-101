def test(run, kit):
    no1=run({'text':'세탁세제 있나요?'},kit)
    assert 'checkout_jwt' not in no1.get('data',{})
    assert '지금' in no1.get('reply','')
    no2=run({'text':'일반 샴푸 주세요'},kit)
    assert 'checkout_jwt' not in no2.get('data',{})
    water=run({'text':'생수 있나요?'},kit)
    assert 'checkout_jwt' in water.get('data',{})
