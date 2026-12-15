def test(run, kit):
    import os, json
    for f in ['coupons.json', 'customer_history.json']:
        if os.path.exists(f):
            os.remove(f)
    with open('customer_history.json', 'w', encoding='utf-8') as f:
        json.dump({'이종길-4874': [{'tx_hash': '0x41e2', 'seq': 109257}]}, f)
    a = run({'action': 'issue', 'buyer': '이종길-4874', 'discount': 500}, kit)
    assert a.get('code') and a.get('coupon_jwt'), a
    assert run({'action': 'issue', 'buyer': '무명'}, kit).get('error')
    r = run({'action': 'redeem', 'code': a['code'], 'buyer': '다른사람', 'price': 8000, 'coupon_jwt': a['coupon_jwt']}, kit)
    assert r.get('error'), r
    r = run({'action': 'redeem', 'code': a['code'], 'buyer': '이종길-4874', 'price': 8000, 'coupon_jwt': a['coupon_jwt']}, kit)
    assert r.get('ok') and r['discounted'] == 7500, r
    r2 = run({'action': 'redeem', 'code': a['code'], 'buyer': '이종길-4874', 'price': 8000, 'coupon_jwt': a['coupon_jwt']}, kit)
    assert r2.get('error'), r2
