def test(run, kit):
    long = '안녕하세요 ' * 40
    r = run({'_compact_test': {'reply': long + ' 기한 3.0일 ', 'state': 'completed', 'data': {'checkout_jwt': 'x', 'sku': 'G1', 'name': '계란 20구', 'grade': 'A', 'price': 5400}}}, kit)
    assert len(r['reply']) <= 200, len(r['reply'])
    assert '사시려면 번호만 말씀하세요' in r['reply'] and 'G1' in r['reply'] and '5,400' in r['reply']
    assert r['data']['checkout_jwt'] == 'x'
    r2 = run({'_compact_test': {'reply': '없습니다 ' * 80, 'state': 'input_required'}}, kit)
    assert len(r2['reply']) <= 200
    cs = [{'name': 'A', 'sku': 'G1', 'grade': 'A', 'price': 1000}, {'name': 'B', 'sku': 'G2', 'grade': 'B', 'price': 2000}, {'name': 'C', 'sku': 'G3', 'grade': 'B', 'price': 3000}]
    r3 = run({'_compact_test': {'reply': 'x' * 300, 'data': {'checkouts': cs}}}, kit)
    assert r3['reply'].count('\n') <= 2 and 'G3' not in r3['reply'] and len(r3['reply']) <= 200