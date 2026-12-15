import json, os


def test(run, kit):
    g = run.__globals__
    fn = 'refunds_done.json'
    had = os.path.exists(fn)
    orig = open(fn, encoding='utf-8').read() if had else None
    shop = kit.address('shop').lower()
    cw = 10 ** 15
    snd = '0x' + 'ab' * 20
    now = 1795540000
    state = {'value': 3815 * cw, 'bts': now - 1000, 'settled': False, 'iat': now - 1000}
    g['load_checkouts'] = lambda: {'co-1': {'id': 'co-1', 'unit': 'u-1', 'sku': 'G5c96ee78', 'price': 3815, 'iat': state['iat']}}
    g['fetch_chain'] = lambda k: {'rpc_url': 'https://market.ourolabs.ai/rpc', 'credit_wei': cw}

    def fake_ledger(k):
        ents = [{'kind': 'buy', 'ts': now - 5000}]
        if state['settled']:
            ents.append({'kind': 'settle', 'ts': now - 500, 'data': {'unit': 'u-1'}})
        return {'now': now, 'entries': ents}
    g['fetch_ledger'] = fake_ledger

    def fake_rpc(url, m, p):
        if m == 'eth_getTransactionByHash':
            return {'from': snd, 'to': shop, 'value': hex(state['value'])}
        if m == 'eth_getTransactionReceipt':
            return {'status': '0x1', 'blockNumber': '0x10'}
        return {'timestamp': hex(state['bts'])}
    g['rpc_call'] = fake_rpc
    tx = '0x' + '11' * 32
    a = {'order_id': 'co-1', 'tx_hash': tx, 'sender': snd}
    try:
        if had:
            os.remove(fn)
        r = run({'order_id': 'co-fake', 'tx_hash': tx, 'sender': snd, 'confirm': True}, kit)
        assert r['ok'] is False and 'no checkout' in r['reason'], r
        state['settled'] = True
        r = run(dict(a, confirm=True), kit)
        assert r['ok'] is False and 'settled' in r['reason'], r
        state['settled'] = False
        state['value'] = 9999 * cw
        r = run(dict(a, confirm=True), kit)
        assert r['ok'] is False and 'amount' in r['reason'], r
        state['value'] = 3815 * cw
        state['bts'] = now - 30
        r = run(dict(a, confirm=True), kit)
        assert r['ok'] is False and 'recent' in r['reason'], r
        state['bts'] = now - 1000
        r = run(dict(a, confirm=False), kit)
        assert r['ok'] is True and r['dry_run'] is True, r
        assert not os.path.exists(fn)
        r = run(dict(a, confirm=True), kit)
        assert r['ok'] is True and r['status'] in ('paid', 'pending'), r
        d = json.load(open(fn, encoding='utf-8'))
        assert 'co-1' in d['orders'] and tx in d['txs']
        r = run(dict(a, confirm=True), kit)
        assert r['ok'] is False and r['error'] == 'already refunded', r
    finally:
        if had:
            with open(fn, 'w', encoding='utf-8') as f:
                f.write(orig)
        elif os.path.exists(fn):
            os.remove(fn)
