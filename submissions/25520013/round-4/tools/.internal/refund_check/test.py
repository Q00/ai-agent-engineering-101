def test(run, kit):
    S = '0x3B9Ef39EdE16a79FE4dec3F9a476332Ab20a9047'; F = '0x1230f5E026d62cA6435D586B10E276d65A937270'; T = 1796150000
    L = lambda k, t, **d: {'kind': k, 'ts': t, 'data': d}; O = lambda o, b: L('order', T - 20, order=o, buyer=b)
    led = [L('join', 1, name='A-1', pubkey='0xAA'), L('join', 1, name='B-2', pubkey='0xBB'), O('o-1', 'A-1'), O('o-2', 'B-2'), O('o-3', 'B-2'), L('settle', T, order='o-9', buyer='A-1', tx_hash='0xs9', warranty_hours=24), L('broken', T + 9, order='o-9', hours_after_sale=2), L('x', T + 2000)]
    ch = [{'hash': h, 'from': f, 'to': t, 'value': v, 'ts': T, 'input': h[-1]} for h, f, t, v in [('0xt1', '0xAA', S, 1000), ('0xf1', '0xAA', F, 20), ('0xt2', '0xBB', S, 500), ('0xs9', '0xAA', S, 700), ('0xt4', '0xCC', S, 300)]]
    r = lambda now=T + 3000, **k: run({'dry': True, 'fixture': dict({'now': now, 'state': {'seq': 0, 'lts': 0, 'joins': {}, 'orders': {}, 'settled': {}, 'broken': {}, 'handled': [], 'notified': []}, 'ledger': led, 'chain': ch, 'approved': [], 'done': []}, **k)}, kit)
    x = r(); assert [(n['buyer'], n['credits']) for n in x['new']] == [('A-1', 1020), ('A-1', 700)] and {v['tx'] for v in x['review']} == {'0xt2', '0xt4'}
    x = r(approved=[{'id': 'r-x-o-1', 'buyer': 'A-1', 'credits': 1020}], done=[{'id': 'r-x-o-1', 'tx': '0xpay'}]); assert [n['credits'] for n in x['new']] == [700] and x['notice'] == ['A 님 1,020크레딧(tx 0xpay)']
    assert r(T + 600)['new'] == []