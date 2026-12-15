def test(run, kit):
    c = lambda s, n: {'sku': s, 'name': n, 'category': '식품>가공', 'list_price': 5000, 'kind': 'food', 'shelf_hours': 720}
    cat = {s: c(s, '라면' + s) for s in ['T1', 'T2', 'T3', 'T4', 'T5', 'S', 'A', 'D', 'E', 'K']}
    msold = {'T1': 5, 'T2': 5, 'T3': 5, 'T4': 5, 'T5': 5, 'S': 1}
    r = run({'_p': {'cat': cat, 'msold': msold, 'cnt': {'A': 2, 'D': 2, 'E': 3, 'K': 2}, 'stock': {'S': 1, 'T1': 2, 'K': 1},
                    'sold24': ['T1', 'T2', 'T3', 'T4', 'T5', 'S', 'A', 'K']}}, kit)
    p = r['plan']
    assert 'D' not in p, p  # no market sale in 24h -> not planned
    assert 'A' in p and p['A'][0] >= 3, p
    assert 'E' in p and p['E'][0] == 2, p  # asked 3 times: exception, 2 units
    assert 'S' not in p, p  # only 2 short and not top5 -> dropped
    assert 'K' not in p, p  # 2 short -> dropped
    assert 'T1' in p, p  # top5 kept even if short
