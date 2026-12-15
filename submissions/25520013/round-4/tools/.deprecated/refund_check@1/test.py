def test(run, kit):
    S = '0x3B9Ef39EdE16a79FE4dec3F9a476332Ab20a9047'; F = '0x1230f5E026d62cA6435D586B10E276d65A937270'; T = 1796150000
    led = [{'kind': 'join', 'ts': 1, 'data': {'name': 'A-1', 'pubkey': '0xAA'}}, {'kind': 'join', 'ts': 1, 'data': {'name': 'B-2', 'pubkey': '0xBB'}},
           {'kind': 'order', 'ts': T - 20, 'data': {'order': 'o-1', 'buyer': 'A-1'}}, {'kind': 'order', 'ts': T - 20, 'data': {'order': 'o-2', 'buyer': 'B-2'}}, {'kind': 'order', 'ts': T - 20, 'data': {'order': 'o-3', 'buyer': 'B-2'}},
           {'kind': 'settle', 'ts': T, 'data': {'order': 'o-9', 'buyer': 'A-1', 'tx_hash': '0xs9', 'warranty_hours': 24}}, {'kind': 'broken', 'ts': T + 9, 'data': {'order': 'o-9', 'hours_after_sale': 2}}]
    ch = [{'hash': '0xt1', 'from': '0xAA', 'to': S, 'value': 1000, 'ts': T, 'input': '0x01'}, {'hash': '0xf1', 'from': '0xAA', 'to': F, 'value': 20, 'ts': T, 'input': '0x01'},
          {'hash': '0xt2', 'from': '0xBB', 'to': S, 'value': 500, 'ts': T, 'input': '0x02'}, {'hash': '0xs9', 'from': '0xAA', 'to': S, 'value': 700, 'ts': T, 'input': '0x09'},
          {'hash': '0xt4', 'from': '0xCC', 'to': S, 'value': 300, 'ts': T, 'input': '0x04'}]
    st = lambda: {'seq': 0, 'lts': 0, 'joins': {}, 'orders': {}, 'settled': {}, 'broken': {}, 'handled': [], 'notified': []}
    r = run({'dry': True, 'fixture': {'now': T + 3000, 'state': st(), 'ledger': led + [{'kind': 'x', 'ts': T + 2000}], 'chain': ch, 'approved': [], 'done': []}}, kit)
    assert [(x['buyer'], x['credits']) for x in r['new']] == [('A-1', 1020), ('A-1', 700)], r
    assert {x['tx'] for x in r['review']} == {'0xt2', '0xt4'}
    r = run({'dry': True, 'fixture': {'now': T + 3000, 'state': st(), 'ledger': led + [{'kind': 'x', 'ts': T + 2000}], 'chain': ch, 'approved': [{'id': 'r-x-o-1', 'buyer': 'A-1', 'credits': 1020}], 'done': [{'id': 'r-x-o-1', 'tx': '0xpay'}]}}, kit)
    assert [x['credits'] for x in r['new']] == [700] and r['notice'] == ['A 님 1,020크레딧(tx 0xpay)']
    assert run({'dry': True, 'fixture': {'now': T + 600, 'state': st(), 'ledger': led + [{'kind': 'x', 'ts': T + 2000}], 'chain': ch, 'approved': [], 'done': []}}, kit)['new'] == []