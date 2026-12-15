def test(run,kit):
    assert run({'text':'김치 문의','data':{}},kit)['testing'] is True
    assert run({'text':'생선 구매','data':{'intent':'buy'}},kit)['testing'] is True
    assert run({'text':'걸이 문의','data':{}},kit)['testing'] is True
    assert run({'text':'상품 목록','data':{}},kit)['testing'] is True
    assert run({'text':'타SKU 구매','data':{'intent':'buy'}},kit)['testing'] is True
