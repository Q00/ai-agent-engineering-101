def test(run, kit):
    g = run.__globals__
    assert g['is_pf']('결제서 서명이 거절됐어요') and g['is_pf']('다시 보내 주세요')
    assert not g['is_pf']('쌀 있나요?')
    assert not g['is_pf']('거절 0x' + 'a' * 64)
    assert run({'_fs': '쌀 주세요'}, kit)['text']