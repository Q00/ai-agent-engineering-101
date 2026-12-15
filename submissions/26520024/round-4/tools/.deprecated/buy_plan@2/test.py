def test(run, kit):
    g = run.__globals__
    NOW = 100000
    cat = [
        {'sku': 'GA1', 'name': '계란 10구', 'category': '식품', 'kind': 'food', 'list_price': 5000, 'shelf_hours': 200},
        {'sku': 'GA2', 'name': '계란 30구', 'category': '식품', 'kind': 'food', 'list_price': 6000, 'shelf_hours': 200},
        {'sku': 'GA3', 'name': '두부', 'category': '식품', 'kind': 'food', 'list_price': 3000, 'shelf_hours': 100},
        {'sku': 'GA4', 'name': '쌀 10kg', 'category': '식품', 'kind': 'food', 'list_price': 30000, 'shelf_hours': 1000},
        {'sku': 'GA5', 'name': '우유', 'category': '식품', 'kind': 'food', 'list_price': 2000, 'shelf_hours': 100},
    ]
    shops = [{'id': 's1', 'stock': {'GA3': 1}}, {'id': 's2', 'stock': {'GA3': 2}}, {'id': 's3', 'stock': [{'sku': 'GA3', 'qty': 1}]}, {'id': 'me', 'stock': {'GA5': 1}}]
    saved = []
    def setup(ledger):
        g['load_catalog'] = lambda k: cat
        g['load_ledger'] = lambda k: {'now': NOW, 'entries': ledger}
        g['load_shops'] = lambda k: shops
        g['load_surge'] = lambda k: []
        g['load_inventory'] = lambda k: {'shop_id': 'me', 'units': [{'sku': 'GA5', 'status': 'stock'}]}
        g['load_restock'] = lambda k: {'now': NOW}
        g['load_unmet'] = lambda k: []
        g['load_history'] = lambda k: []
        g['save_plan'] = lambda p: saved.append(p)
    setup([{'kind': 'settle', 'ts': NOW - 100, 'data': {'sku': 'GA1', 'amount': 5000, 'shop': 's1'}},
           {'kind': 'settle', 'ts': NOW - 200, 'data': {'sku': 'GA1', 'amount': 5000, 'shop': 's2'}}])
    r = run({}, kit)
    assert r['ok'], r
    skus = [i['sku'] for i in r['items']]
    assert skus[0] == 'GA1', skus
    assert 'GA2' in skus and skus.index('GA1') < skus.index('GA2')
    assert 'GA3' not in skus and r['excluded'].get('herd', 0) >= 1
    assert 'GA4' not in skus and r['excluded'].get('pricey_unsold') == 1
    ga5 = [i for i in r['items'] if i['sku'] == 'GA5']
    assert ga5 and ga5[0]['qty'] == 0, r['items']
    assert 'held_unsold' not in r['excluded'] and r['held_refill'] == 1
    assert r['fallback'] is False and saved and saved[-1]['made_at'] == NOW
    for i in r['items']:
        assert set(i) >= {'sku', 'name', 'qty', 'list_price', 'score', 'why'}
    setup([{'type': 'settle', 'ts': NOW - 50, 'item': 'GA1', 'shop': 's1', 'data': {'amount': 5000}},
           {'type': 'settle', 'ts': NOW - 60, 'data': {'item': 'GA1', 'amount': 5000, 'shop': 's2'}}])
    r = run({}, kit)
    assert r['ok'] and r['items'][0]['sku'] == 'GA1' and r['fallback'] is False, r
    r = run({'budget': 10000}, kit)
    assert r['ok'] and r['est_cost'] <= 10000, r
    assert sum(0.6 * i['list_price'] * i['qty'] for i in r['items']) <= 10000
    setup([])
    r = run({}, kit)
    assert r['ok'] and r['fallback'] is True
    assert all(i['list_price'] < 15000 for i in r['items'])
