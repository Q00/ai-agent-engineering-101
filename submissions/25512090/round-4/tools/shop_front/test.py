def test(run, kit):
    import json
    r = run({'text': '살게 주스'}, kit)
    assert isinstance(r, dict)
    assert 'reply' in r and 'state' in r
    r2 = run({'text': '주스 얼마예요?', 'data': {'coupon_code': 'X'}}, kit)
    assert isinstance(r2, dict) and 'reply' in r2
    return {'ok': True}
