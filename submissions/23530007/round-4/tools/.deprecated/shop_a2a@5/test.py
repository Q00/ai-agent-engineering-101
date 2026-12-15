def test(run, kit):
    r = run({'text': '쌀 5kg 있나요?', 'data': {}, 'claimed_from': 'x'}, kit)
    assert isinstance(r, dict) and (r.get('reply') or r.get('defer'))
    r = run({'text': '환불 해주세요', 'data': {}, 'claimed_from': 'x'}, kit)
    assert r.get('defer')
    r = run({'text': '우유', 'data': 5, 'claimed_from': None}, kit)
    assert isinstance(r, dict) and r.get('reply')