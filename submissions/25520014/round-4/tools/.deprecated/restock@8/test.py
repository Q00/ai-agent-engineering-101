def test(run, kit):
    import time
    now = time.time()
    win = {'opens_at': now - 10, 'closes_at': now + 500}
    def mk(goods):
        return {'window': win, 'balance': 9000000, 'credit_wei': 1, 'quote': {'quote': 'q1', 'goods': goods, 'storage': 0, 'pay': {'to': '0x' + '1' * 40, 'wei': goods, 'data': '0x'}}}
    r = run({'items': [{'sku': 'G0467ce40', 'qty': 1}], 'dry_run': True, 'mock': mk(14190)}, kit)
    assert r['bought'][0]['action'] == 'reject_unit_cap', r
    r = run({'items': [{'sku': 'G0467ce40', 'qty': 1}], 'dry_run': True, 'mock': mk(9500)}, kit)
    assert r['bought'][0]['action'] == 'bought', r
    r = run({'items': [{'sku': 'G999', 'qty': 1, 'trial': True}], 'dry_run': True, 'mock': mk(12000)}, kit)
    assert r['bought'][0]['action'] == 'reject_unit_cap', r
    r = run({'items': [{'sku': 'G08f8a849', 'qty': 2}], 'dry_run': True, 'mock': mk(20000)}, kit)
    assert r['bought'][0]['action'] == 'bought', r
