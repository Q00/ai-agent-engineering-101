def test(run, kit):
    a = run({'_fs': '계란 20구랑 총각김치 있어요? 신선한 걸로요'}, kit)['text']
    assert '신선' not in a and '총각김치' in a, a
    c = run({'_fs': '쌀 있나요?'}, kit)['text']
    assert c == '쌀 있나요?'
    r = run({'_rp': {'reply': 'a' * 500, 'data': {'checkouts': [{'sku': 'G1'}, {'sku': 'G2'}]}}}, kit)
    assert r['skus'] == ['G1', 'G2'] and len(r['a']) == 200 and len(r['q']) == 120 and r['ms'] == 12, r
    r = run({'_rp': {'defer': True}}, kit)
    assert r['a'] == '(defer)' and r['skus'] == []
