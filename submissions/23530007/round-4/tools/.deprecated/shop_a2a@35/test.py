def test(run, kit):
    a = run({'_fs': '계란 20구랑 총각김치 있어요? 신선한 걸로요'}, kit)['text']
    assert '신선' not in a and '총각김치' in a, a
    assert run({'_fs': '쌀 있나요?'}, kit)['text'] == '쌀 있나요?'
    r = run({'_rp': {'reply': 'a' * 500, 'data': {'checkouts': [{'sku': 'G1'}, {'sku': 'G2'}]}}}, kit)
    assert r['skus'] == ['G1', 'G2'] and len(r['a']) == 200 and r['ms'] == 12, r
    r = run({'_dc': '과일 재고 수량은'}, kit)
    assert '수량' not in r['clean'] and '과일' in r['clean'], r
