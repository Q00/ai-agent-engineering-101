def test(run, kit):
    g = run.__globals__
    assert '계란' in g['keywords']('한계란 무항생제 유정란 20구')[0] and '20구' in g['keywords']('한계란 무항생제 유정란 20구')
    assert len(g['routine']('안녕하세요. 실제 등급, 소비기한, 현재 가격을 확인해 주시고 서명된 checkout_jwt도 보내주세요.')) <= 8   # routine phrases leave almost nothing
    assert run({'text': '계란 있어요?'}, kit)['goes_to_manager'] is False
    assert run({'text': '오늘 저녁 반찬 추천해 주세요'}, kit)['goes_to_manager'] is True
    assert run({'text': '계란이랑 두부 주세요'}, kit)['goes_to_manager'] is True          # several items
