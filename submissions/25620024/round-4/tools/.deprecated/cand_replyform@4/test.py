def test(run, kit):
    r=run({'customer_text':'냉장두부를 찾고 멸균두부는 제외해 주세요','lots':[{'name':'상온 멸균두부','sku':'A'},{'name':'냉장두부','sku':'B'}]},kit)
    assert r['chosen']['sku']=='B'
    r=run({'customer_text':'멸균두부는 빼 주세요','lots':[{'name':'상온 멸균두부','sku':'A'}]},kit)
    assert r['chosen'] is None
    r=run({'customer_text':'두부 주세요','lots':[{'name':'냉장두부','sku':'B'}]},kit)
    assert r['chosen']['sku']=='B'
