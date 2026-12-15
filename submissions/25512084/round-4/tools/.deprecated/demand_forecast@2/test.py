import json, os, time

def test(run, kit):
    os.makedirs('data', exist_ok=True)
    now = time.time()
    hist = {'settlements': []}
    # buyer with 5 events every 10h
    for i in range(5):
        hist['settlements'].append({'seq': i+1, 'buyer_id': '김테스트-0001', 'sku': 'G1111aaaa', 'product_name': '국산 쌀 2kg', 'grade': 'B', 'amount': 5000.0, 'timestamp': now - (48 - i*10)*3600})
    for i in range(3):
        hist['settlements'].append({'seq': 100+i, 'buyer_id': '이테스트-0002', 'sku': 'G2222bbbb', 'product_name': '신선 두부', 'grade': 'A', 'amount': 4000.0, 'timestamp': now - (40 - i*12)*3600})
    hist['settlements'].append({'seq': 999, 'buyer_id': 'synthetic-testbuyer', 'sku': 'GX', 'amount': 1, 'timestamp': now})
    with open('data/_df_test.json', 'w', encoding='utf-8') as f:
        json.dump(hist, f, ensure_ascii=False)
    r = run({'horizon_hours': 72, 'holdout': 1, 'history_path': 'data/_df_test.json'}, kit)
    assert r['records_used'] == 8, r['records_used']
    assert len(r['buyer_sku_forecasts']) == 2
    v = r['validation']
    assert 'individual_median_model' in v and 'popularity_baseline' in v
    assert v['predictions'] >= 1
    assert r['product_ranking'][0]['sku'] in ('G1111aaaa','G2222bbbb')
    assert 'village' in r
