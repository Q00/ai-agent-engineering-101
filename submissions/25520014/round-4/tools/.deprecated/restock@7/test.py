def test(run, kit):
    import time
    now = time.time()
    win = {'opens_at': now - 10, 'closes_at': now + 500}
    q = {'quote': 'q1', 'goods': 10000, 'storage': 5000, 'pay': {'to': '0x' + '1' * 40, 'wei': 15000, 'data': '0x'}}
    base = {'dry_run': True, 'items': [{'sku': 'S1', 'qty': 2}], 'mock': {'window': win, 'balance': 9000000, 'quote': q, 'log': []}}
    r = run(base, kit)
    assert r['bought'][0]['action'] == 'bought'
    assert r['bought'][0]['unit_cost'] == 5000
    st = [w['status'] for w in r['writes']]
    assert st == ['paying', 'paid', 'done'], st
    assert r['writes'][0]['goods_total'] == 10000 and r['writes'][0]['storage'] == 5000
    dup = dict(base)
    dup['mock'] = dict(base['mock'], log=[{'sku': 'S1', 'quote': 'q0', 'wei': 1, 'status': 'paying', 'ts': now}])
    r = run(dup, kit)
    assert r['bought'][0]['action'] == 'skip_paying' and r['writes'] == []
    lo = dict(base)
    lo['mock'] = dict(base['mock'], balance=2500100)
    assert run(lo, kit)['bought'][0]['action'] == 'reject_limit'
    big = dict(base)
    big['mock'] = dict(base['mock'], quote={'quote': 'q2', 'goods': 190000, 'storage': 10000, 'pay': {'to': '0x' + '1' * 40, 'wei': 200000, 'data': '0x'}})
    assert run(big, kit)['bought'][0]['action'] == 'reject_limit'
    stk = dict(base)
    stk['stock_cost'] = 595000
    assert run(stk, kit)['bought'][0]['action'] == 'reject_limit'
    tr = {'dry_run': True, 'items': [{'sku': 'T1', 'qty': 1, 'trial': True}], 'sold': [], 'mock': dict(base['mock'], log=[{'sku': 'T1', 'quote': 'q9', 'wei': 1, 'status': 'done', 'ts': now - 200000}])}
    assert run(tr, kit)['bought'][0]['action'] == 'skip_trial_unsold'
