def test(run, kit):
    assert run({'_fs': '신선한 계란 주세요'}, kit)['text'] == '계란 주세요'
    assert run({'_fs': '사과 2kg\n주세요'}, kit)['text'] == '사과 2kg 주세요'
    assert run({'_nc': 'C등급은 빼고요'}, kit)['nc'] is True
    assert run({'_nc': '사과 2kg 주세요'}, kit)['nc'] is False
    assert run({'_pe': '0x' + 'a' * 64}, kit)['pe'] is True
    r = run({'text': '사과 2kg 주세요', 'claimed_from': '시험손님', 'data': None}, kit)
    assert isinstance(r, dict) and (r.get('reply') or r.get('defer') is not None)
