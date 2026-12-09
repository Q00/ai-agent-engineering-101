def test(run, kit):
    assert run({'text':'Gca5eec8 사이즈 문의합니다 구매하고 싶어요','data':{}},kit).get('defer') is True
    assert run({'text':'Gca5eec8 얼마예요?','data':{}},kit).get('defer') is True
    assert run({'text':'잘못된 SKU 구매할게요','data':{}},kit).get('defer') is True
