import json


def test(run, kit):
    g = run.__globals__
    me = kit.address('shop').lower()
    cw = 10 ** 18
    buyer = '0x' + '1' * 40
    faucet = '0x' + '2' * 40
    chain = {'rpc_url': 'http://rpc.test', 'credit_wei': str(cw), 'faucet': faucet, 'token': '0x' + '3' * 40}
    ledger = {'entries': [{'seq': 1, 'kind': 'settle', 'data': {'shop': kit.name, 'amount': 2000, 'tx': '0xother'}}]}
    net = 2000 - 20 - 210

    def fake_get(url, headers=None):
        return chain if url.endswith('/api/chain') else ledger

    state = {'bad_block': None, 'bad_head': False}

    def fake_rpc(url, calls):
        out = []
        for i, (m, p) in enumerate(calls):
            if m == 'eth_blockNumber':
                out.append({'id': i, 'error': {'code': -1}} if state['bad_head'] else {'id': i, 'result': hex(16)})
            elif m == 'eth_getBlockByNumber':
                n = int(p[0], 16)
                if n == state['bad_block']:
                    out.append({'id': i, 'error': {'code': -32000, 'message': 'boom'}})
                    continue
                txs = []
                if n == 16:
                    txs = [{'hash': '0xa1', 'from': buyer, 'to': me, 'value': hex(net * cw)},
                           {'hash': '0xa2', 'from': buyer, 'to': me, 'value': hex(500 * cw)},
                           {'hash': '0xa3', 'from': faucet, 'to': me, 'value': hex(9 * cw)}]
                out.append({'id': i, 'result': {'number': hex(n), 'timestamp': hex(1000 + 2 * n), 'transactions': txs}})
            elif m == 'eth_getLogs':
                out.append({'id': i, 'result': []})
            else:
                out.append({'id': i, 'result': None})
        return out

    def fake_load(name):
        return [{'checkout_id': 'co-1', 'price': 500, 'unit': 'u1', 'item': 'S1'}] if name == 'checkouts.json' else None

    g['http_get'] = fake_get
    g['rpc_batch'] = fake_rpc
    g['load_json'] = fake_load

    r = run({}, kit)
    json.dumps(r)
    assert r['ok'] is True, r['errors']
    assert r['blocks_scanned'] == 17
    assert r['count'] == 3
    by = {x['tx']: x for x in r['inflows']}
    assert by['0xa1']['label'] == 'settled', by['0xa1']
    assert by['0xa2']['label'] == 'unsettled'
    assert by['0xa2']['possible_payment_for'][0]['id'] == 'co-1'
    assert by['0xa3']['label'] == 'market'
    assert r['inflows'][0]['label'] == 'unsettled'
    assert 'faucet' in r['market_keys'] and 'token' not in r['market_keys']

    state['bad_block'] = 5
    r = run({}, kit)
    assert r['ok'] is False and any('boom' in e for e in r['errors']), r['errors']
    assert r['blocks_scanned'] == 16

    state['bad_block'] = None
    state['bad_head'] = True
    r = run({}, kit)
    assert r['blocks_scanned'] == 0 and 'no blocks scanned' in r['errors'] and r['ok'] is False
