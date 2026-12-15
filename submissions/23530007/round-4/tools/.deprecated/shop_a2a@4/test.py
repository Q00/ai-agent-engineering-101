def test(run, kit):
    r = run({'text': '고장났어요', 'claimed_from': 'x'}, kit)
    assert r.get('defer')
    r = run({'text': '우유나 두유, 계란 중 있는 게 있나요', 'claimed_from': 'x'}, kit)
    assert r.get('reply')