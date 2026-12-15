def test(run, kit):
    import time
    now = time.time()
    win = {'opens_at': now - 10, 'closes_at': now + 500}
    q = {'quote': 'q1', 'pay': {'to': '0x' + '1' * 40, 'wei': 33900, 'data': '0x'}}
    base = {'dry_run': True, 'items': [{'sku': 'S1', 'qty': 3}], 'mock': {'window': win, 'balance': 9000000, 'quote': q, 'log': []}}
    r = run(base, kit)
    assert r['bought'][0]['action'] == 'bought'
    st = [w['status'] for w in r['writes']]
    assert st == ['paying', 'paid', 'done'], st
    # 같은 SKU 두 번 결제 안 함
    dup = dict(base)
    dup['mock'] = dict(base['mock'], log=[{'sku': 'S1', 'quote': 'q0', 'wei': 1, 'status': 'paying', 'ts': now}])
    r = run(dup, kit)
    assert r['bought'][0]['action'] == 'skip_paying' and r['writes'] == []
    # 한도 넘으면 거절 (잔고 바닥, 창 한도)
    lo = dict(base)
    lo['mock'] = dict(base['mock'], balance=2500100)
    assert run(lo, kit)['bought'][0]['action'] == 'reject_limit'
    big = dict(base)
    big['mock'] = dict(base['mock'], quote={'quote': 'q2', 'pay': {'to': '0x' + '1' * 40, 'wei': 200000, 'data': '0x'}})
    assert run(big, kit)['bought'][0]['action'] == 'reject_limit'
    # 48시간 안 팔린 시험품 재구매 안 함
    tr = {'dry_run': True, 'items': [{'sku': 'T1', 'qty': 1, 'trial': True}], 'sold': [], 'mock': dict(base['mock'], log=[{'sku': 'T1', 'quote': 'q9', 'wei': 1, 'status': 'done', 'ts': now - 200000}])}
    assert run(tr, kit)['bought'][0]['action'] == 'skip_trial_unsold'
