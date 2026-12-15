def test(run, kit):
    r = run({'text': '안녕하세요'}, kit)
    assert isinstance(r.get('reply'), str)
    assert r.get('state') in ('input_required', 'completed', 'rejected')
    r2 = run({'text': '없는물건 주세요', 'data': {'checkout_id': 'co-none', 'receipt': {'amount': 1}}}, kit)
    assert r2.get('state') == 'rejected'
    r3 = run({'text': '목록 보여주세요'}, kit)
    assert isinstance(r3.get('reply'), str)
    return True
