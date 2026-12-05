def test(run, kit):
    me = kit.name
    w = 'https://a.x'
    R = [{'kind': 'join', 'data': {'name': me, 'url': w}}, {'kind': 'supply', 'data': {'shop': me, 'qty': 1, 'total': 1000, 'units': ['u1']}}, {'kind': 'settle', 'data': {'shop': w + '/', 'unit': 'u1', 'sku': 'S', 'amount': 2000}}, {'kind': 'settle', 'data': {'shop': 'https://b.x', 'unit': 'u9', 'amount': 5000}}, {'kind': 'expire', 'data': {'shop': me, 'cost': 500}}]
    o = run({'test_rows': R}, kit)
    assert o['sales'] == 1 and o['gross'] == 2000 and o['net_known'] == 770 and o['expired_cost'] == 500, o
    S = R + [{'seq': 7, 'kind': 'settle', 'data': {'order': 'o1', 'shop': w, 'sealed': 'h'}}, {'seq': 8, 'kind': 'settle', 'data': {'order': 'o2', 'shop': 'https://b.x', 'sealed': 'h2'}}]
    o = run({'test_rows': S, 'test_sealed': {'7': {'shop': w, 'unit': 'u1', 'sku': 'S', 'amount': 3000, 'buyer': '김손님-1a2b'}}}, kit)
    assert o['sales'] == 2 and o['gross'] == 5000 and o['items'][-1] == ['S', 3000] and o['buyers'] == {'김손님-1a2b': 1}, o
    B = S + [{'seq': 9, 'kind': 'broken', 'data': {'order': 'o1', 'shop': w, 'hours_after_sale': 2.4, 'sealed': 'x'}},
             {'seq': 10, 'kind': 'broken', 'data': {'order': 'o2', 'shop': 'https://b.x', 'hours_after_sale': 1}},
             {'seq': 11, 'kind': 'broken', 'data': {'order': 'o3', 'shop': w, 'hours_after_sale': 1}}]
    M = {'7': {'order': 'o1', 'shop': w, 'unit': 'u1', 'sku': 'G0667d440', 'amount': 295000, 'buyer': '김손님-1a2b', 'warranty_hours': 72}}
    o = run({'test_rows': B, 'test_sealed': M, 'test_our_sealed': M}, kit)
    assert o['broken'] == ['o1', 'o3'] and o['warranty_due'] == ['o1'] and o['sales'] == 2, o
    o = run({'test_rows': B, 'test_sealed': M, 'test_our_sealed': M, 'test_refunded': {'done': {'o1': {'status': 'sent'}}}}, kit)
    assert o['warranty_due'] == [], o
    o = run({'test_rows': R, 'test_our_sealed': M, 'test_broken_rec': [{'order': 'o1', 'hours_after_sale': 2.4}]}, kit)
    assert o['broken'] == [] and o['warranty_due'] == ['o1'], o
    M2 = dict(M, **{'8': {'order': 'o3', 'shop': w, 'unit': 'u3', 'sku': 'G000f6cda', 'amount': 136900, 'buyer': '이손님-3c4d', 'warranty_hours': 72}})
    o = run({'test_rows': B, 'test_sealed': M, 'test_our_sealed': M2}, kit)
    assert o['broken'] == ['o1', 'o3'] and o['warranty_due'] == ['o1', 'o3'], o
    o = run({'test_rows': B, 'test_sealed': M, 'test_our_sealed': M2, 'test_crefunded': {'done': {'o1': {'status': 'sent'}}}}, kit)
    assert o['warranty_due'] == ['o3'], o
    # v7 (owner 2026-12-05 '다른 것들도 자동 환불 되게 고쳐줘'): a broken Kleenex (no warranty_hours) is due too; a break
    # recorded more than 72 h after the sale is not
    M3 = dict(M, **{'8': {'order': 'o3', 'shop': w, 'unit': 'u3', 'sku': 'Ge7c7a1f6', 'amount': 17363, 'buyer': '엄손님-d1bd'}})
    o = run({'test_rows': B, 'test_sealed': M, 'test_our_sealed': M3}, kit)
    assert o['broken'] == ['o1', 'o3'] and o['warranty_due'] == ['o1', 'o3'], o
    o = run({'test_rows': R, 'test_our_sealed': M3, 'test_broken_rec': [{'order': 'o3', 'hours_after_sale': 1.73}, {'order': 'o1', 'hours_after_sale': 80}]}, kit)
    assert o['warranty_due'] == ['o3'], o
    o = run({'test_rows': R, 'test_our_sealed': M3, 'test_broken_rec': [{'order': 'o3', 'hours_after_sale': 1.73}], 'test_crefunded': {'done': {'o3': {'status': 'sent'}}}}, kit)
    assert o['warranty_due'] == [], o
    return True
