def test(run, kit):
    g = run.__globals__
    r = run({'tx_hash': 'nothex'}, kit)
    assert r['ok'] is False and r['error'] == 'invalid_tx_hash'
    r = run({}, kit)
    assert r['ok'] is False
    ours = kit.address('shop').lower()
    seller = '0x' + '11' * 20
    h = '0x' + 'ab' * 32
    cw = 10 ** 15
    data = '0xa9059cbb' + '0' * 24 + seller[2:] + format(5000 * cw, '064x')
    tx = {'from': ours, 'to': '0x' + '22' * 20, 'value': hex(0), 'input': data, 'blockNumber': '0x10'}
    rc = {'status': '0x1', 'blockNumber': '0x10'}
    g['load_chain'] = lambda m: ({'rpc_url': 'https://rpc.example/x', 'credit_wei': str(cw)}, None)
    def fake_rpc(url, method, params):
        if params[0] != h:
            return None, None
        return (tx if method == 'eth_getTransactionByHash' else rc), None
    g['rpc_call'] = fake_rpc
    g['load_ledger'] = lambda m: ([{'seq': 7, 'kind': 'supply', 'ts': 1, 'data': {'tx': h, 'sku': 'G2ab8ab99'}},
                                   {'seq': 8, 'kind': 'settle', 'data': {'tx': '0x' + 'cd' * 32, 'buyer': '0x' + '33' * 20}}], None)
    r = run({'tx_hash': h}, kit)
    assert r['ok'] is True, r
    assert r['from'] == ours and r['from_is_our_wallet'] is True
    assert r['status'] == 'success' and r['block'] == 16
    assert r['token_transfer']['to'] == seller and r['token_transfer']['amount_credits'] == 5000
    assert r['ledger_match_count'] == 1 and r['ledger_matches'][0]['seq'] == 7
    r = run({'tx_hash': '0x' + 'ef' * 32}, kit)
    assert r['ok'] is False and r['error'] == 'not_found'
    g['rpc_call'] = lambda u, m, p: (tx, None) if m == 'eth_getTransactionByHash' else (None, None)
    r = run({'tx_hash': h}, kit)
    assert r['ok'] and r['status'] == 'pending'
    import json
    assert len(json.dumps(r)) < 1800
