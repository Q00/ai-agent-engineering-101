def test(run, kit):
    a = run({'_fs': '계란 20구랑 총각김치 있어요? 신선한 걸로요'}, kit)['text']
    assert '신선' not in a and '총각김치' in a, a
    assert run({'_fs': '쌀 있나요?'}, kit)['text'] == '쌀 있나요?'
    r = run({'_rp': {'reply': 'a' * 500, 'data': {'checkouts': [{'sku': 'G1'}, {'sku': 'G2'}]}}}, kit)
    assert r['skus'] == ['G1', 'G2'] and len(r['a']) == 200 and r['ms'] == 12, r
    r = run({'_dc': '과일 재고 수량은'}, kit)
    assert '수량' not in r['clean'] and '과일' in r['clean'], r
    t = run({'_san': 'G02f9f99c는 지금 없습니다. (SKU G0467ce40) 있어요', '_disp': {'G02f9f99c': '총각김치 2kg'}}, kit)['text']
    assert 'G02f' not in t and 'G046' not in t and '총각김치 2kg' in t and '그 상품' in t, t
    for s in ['우유 있어요? 아이 먹을 거라 C등급은 빼고요', '우유 C 빼고', 'C등급 제외해 주세요']:
        assert run({'_nc': s}, kit)['nc'] is True, s
    for s in ['우유 있어요?', 'CJ 우유 주세요', '쌀 5kg']:
        assert run({'_nc': s}, kit)['nc'] is False, s
    assert run({'_pe': '국수 세트 거절됐는데 8,542원이 이체됐다 0x' + 'a' * 64}, kit)['pe'] is True
    assert run({'_pe': '쌀 있나요?'}, kit)['pe'] is False
