def test(run, kit):
    r=run({'text':'재고와 가격 알려주세요'},kit)
    assert r['state']=='input_required'
    assert 'CREDENCE' in r['reply']
