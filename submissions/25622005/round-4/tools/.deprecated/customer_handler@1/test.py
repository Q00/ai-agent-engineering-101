def test(run, kit):
    x=run({'text':'상품 추천 부탁해요'},kit)
    assert x['state']=='input_required'
    assert 'soonyshop' in x['reply']
