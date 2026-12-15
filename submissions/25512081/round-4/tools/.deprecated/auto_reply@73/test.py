def test(run, kit):
    units = [{'unit': 'u-test1', 'sku': 'G1', 'name': '몽베스트 생수 2L', 'grade': 'A', 'cost': 1000, 'list_price': 3000, 'expires_at': 0}]
    pr = {'override': {}, 'median': {'G1': 2500}, 'A': 0.9, 'B': 0.8, 'C': 0.57}
    r = run({'text': '생수 한 개 주세요', '_units': units, '_prices': pr, '_buyers': {}, '_referrals': {}}, kit)
    assert r['state'] == 'completed'
    assert set(r['data']['payload'].keys()) == {'item', 'price', 'unit', 'task'}
    assert r['data']['payload']['price'] >= 1323
    r2 = run({'text': '생수 소개로 왔어요 이창희 소개', '_units': units, '_prices': pr, '_buyers': {'이창희': 2}, '_referrals': {}}, kit)
    assert r2['data']['payload']['price'] < r['data']['payload']['price']
    assert r2['data']['payload']['price'] >= 1323
    return True
