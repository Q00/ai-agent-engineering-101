import json

OUR = '0x' + 'd9' * 20
FAUCET = '0x' + 'fa' * 20
OTHER = '0x' + '11' * 20
B1 = '0x' + 'b1' * 20
B2 = '0x' + 'b2' * 20
B3 = '0x' + 'b3' * 20
CW = 1000


def test(run, kit):
    g = run.__globals__
    state = {'txs': []}

    def fake_http(url, params=None, token=None):
        if url.endswith('/api/chain'):
            return 200, {'rpc_url': 'http://rpc.fake', 'credit_wei': CW, 'faucet': FAUCET}
        if '/api/ledger' in url:
            return 200, {'entries': [{'seq': 11, 'kind': 'settle', 'ts': 1, 'data': {'shop': kit.name, 'amount': 5000, 'unit': 'u1', 'tx': '0xabc'}}]}
        return 404, None

    def fake_rpc(rpc, method, params):
        if method == 'eth_blockNumber':
            return hex(100)
        if method == 'eth_getBlockByNumber':
            b = int(params[0], 16)
            return {'number': hex(b), 'timestamp': hex(1000000 + 2 * b), 'transactions': state['txs'] if b == 100 else []}
        if method == 'eth_getLogs':
            return []
        return None

    g['http_get'] = fake_http
    g['rpc_call'] = fake_rpc
    g['get_our_address'] = lambda k: OUR
    g['get_token'] = lambda k: 'tok'
    g['load_checkouts'] = lambda: [{'id': 'co-1', 'unit': 'u2', 'sku': 'S1', 'price': 4000}]

    r = run({}, kit)
    assert r['ok'] is True and r['count'] == 0, r

    def tx(h, frm, to, cr):
        return {'hash': '0x' + h * 64, 'from': frm, 'to': to, 'value': hex(cr * CW)}
    state['txs'] = [tx('1', B1, OUR, 5000 - 50 - 210), tx('2', B2, OUR, 4000), tx('3', FAUCET, OUR, 500), tx('4', B3, OUR, 777), tx('5', B1, OTHER, 900)]
    r = run({}, kit)
    assert r['ok'] is True, r
    assert r['count'] == 4, r
    by = {x['tx_hash'][2:3]: x for x in r['inflows']}
    assert by['1']['kind'] == 'settled' and by['1']['settled'] is True and by['1']['seq'] == 11, by['1']
    assert by['2']['kind'] == 'unsettled' and by['2']['possible_payment_for'][0]['id'] == 'co-1', by['2']
    assert by['3']['kind'] == 'market', by['3']
    assert by['4']['kind'] == 'other', by['4']
    assert '5' not in by
    assert r['inflows'][0]['kind'] == 'unsettled'
    assert r['unsettled_count'] == 1 and r['market_count'] == 1 and r['other_count'] == 1 and r['settled_count'] == 1
    for k in ('blocks_scanned', 'window_covered_s', 'truncated', 'errors'):
        assert k in r
    assert len(json.dumps(r)) < 6000
