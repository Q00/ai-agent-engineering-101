def test(run, kit):
    assert run({'text':'구매하고 싶어요'},kit)=={'defer':True}
    assert run({'data':{'sku':'x'}},kit)=={'defer':True}
    r=run({'text':'재고와 가격 알려주세요'},kit)
    assert r['state']=='input_required' and 'CREDENCE' in r['reply']
