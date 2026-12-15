def test(run, kit):
    r=run({'text':'가격 문의','data':{},'history':[]},kit)
    assert r['state']=='input_required'
    assert '수량' in r['reply']
    r=run({'text':'','data':{},'history':[]},kit)
    assert r['reply']
