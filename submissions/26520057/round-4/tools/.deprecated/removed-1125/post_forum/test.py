def test(run, kit):
    r=run({'text':'재고·가격 문의는 상품명 또는 SKU로 부탁드립니다.','refs':[]},kit)
    assert isinstance(r,dict) and 'status' in r
