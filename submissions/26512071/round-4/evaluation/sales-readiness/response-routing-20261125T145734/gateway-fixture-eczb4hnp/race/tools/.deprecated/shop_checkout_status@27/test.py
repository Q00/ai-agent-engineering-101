def test(run,kit):
    assert run({'text':'김치 문의','data':{}},kit)['testing'] is True
    assert run({'text':'김치와 G0026722f 가격','data':{}},kit)['testing'] is True
    assert run({'text':'사과 가격','data':{}},kit)['testing'] is True
    assert run({'text':'상품과 가격 정보','data':{}},kit)['testing'] is True
    assert run({'text':'구매','data':{'intent':'buy','sku':'G0026722f'}},kit)['testing'] is True
