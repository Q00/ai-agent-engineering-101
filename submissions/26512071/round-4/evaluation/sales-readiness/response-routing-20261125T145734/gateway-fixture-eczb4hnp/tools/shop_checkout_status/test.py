def test(run,kit):
    assert run({'text':'김치 문의','data':{}},kit)['testing'] is True
    assert run({'text':'G0026722f 가격만 문의합니다','data':{}},kit)['testing'] is True
    assert run({'text':'G0026722f G99999999 가격','data':{}},kit)['testing'] is True
    assert run({'text':'걸이와 사과 가격','data':{}},kit)['testing'] is True
    assert run({'text':'G99999999 걸이 가격','data':{}},kit)['testing'] is True
    assert run({'text':'구매','data':{'intent':'buy','sku':'G0026722f'}},kit)['testing'] is True
