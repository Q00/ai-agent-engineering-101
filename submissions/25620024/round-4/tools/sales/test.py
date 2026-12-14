def test(run, kit):
    g = run.__globals__
    assert g['is_ours']({'shop': 'https://x.example/'}, '아마-ZONE', 'https://x.example')
    assert g['is_ours']({'shop': '아마-ZONE'}, '아마-ZONE', None) and not g['is_ours']({'shop': 'https://y'}, '아마-ZONE', 'https://x')
    assert g['is_ours']({'shop': 'https://old.example'}, '아마-ZONE', ['https://new.example', 'https://old.example/'])   # an earlier tunnel URL
    assert run({'customer': '처음 온 손님-zz'}, kit) == {'ok': True, 'purchases': 0, 'regular_discount_pct': 0}
