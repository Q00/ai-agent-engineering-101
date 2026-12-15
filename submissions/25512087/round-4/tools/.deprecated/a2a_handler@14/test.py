def test(run, kit):
    for q in ['세탁세제','일반 샴푸']:
        x=run({'text':q},kit); assert 'checkout_jwt' not in x.get('data',{}); assert '없습니다' in x['reply']
    x=run({'text':'생수'},kit)
    assert 'checkout_jwt' in x.get('data',{}) or '없습니다' in x['reply']
