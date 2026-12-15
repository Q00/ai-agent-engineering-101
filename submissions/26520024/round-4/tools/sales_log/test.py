def test(run, kit):
    g = run.__globals__
    NOW = 1795618791
    me = kit.name

    def mk(n_old_ts):
        ents = [
            {'seq': 1, 'kind': 'supply', 'ts': n_old_ts, 'data': {'shop': me, 'units': ['u1', 'u2', 'u3']}},
            {'seq': 2, 'kind': 'supply', 'ts': NOW - 100, 'data': {'shop': 'other', 'units': ['x9']}},
            {'seq': 3, 'kind': 'settle', 'ts': NOW - 600, 'amount': 2581, 'data': {'unit': 'u1', 'sku': 'G159be1f8'}},
            {'seq': 4, 'kind': 'settle', 'ts': NOW - 300, 'data': {'unit': 'u2', 'sku': 'Gaa'}},
            {'seq': 5, 'kind': 'settle', 'ts': NOW - 200, 'amount': 999, 'data': {'unit': 'x9'}},
            {'seq': 6, 'kind': 'settle', 'ts': NOW - 8 * 3600, 'amount': 500, 'data': {'unit': 'u3'}},
        ]
        return ents

    # 1) normal, horizon reached on first page
    def fake1(url):
        if 'restock' in url:
            return 200, {'now': NOW}, None, None
        return 200, {'now': NOW, 'entries': mk(NOW - 50 * 3600), 'truncated': True}, None, None
    g['http_get'] = fake1
    r = run({}, kit)
    assert isinstance(r, dict) and r['ok'] is True, r
    assert isinstance(r['sales'], list) and r['count'] == 1, r
    assert r['sales'][0]['net'] == 2581 - 25 - 210
    assert r['skipped_no_amount'] == 1
    assert r['horizon_reached'] is True and r['truncated_left'] is False, r

    # 2) no market now anywhere
    def fake2(url):
        if 'restock' in url:
            return 0, None, None, 'network: X'
        return 200, {'entries': mk(NOW - 100)}, None, None
    g['http_get'] = fake2
    r = run({}, kit)
    assert r['ok'] is False and r['error'] == 'no market now', r
    assert r['sales'] == [] and r['count'] == 0

    # 3) second page fails before horizon
    def fake3(url):
        if 'restock' in url:
            return 200, {'now': NOW}, None, None
        if 'after=-3000' in url:
            big = mk(NOW - 3600) + [{'seq': 100 + i, 'kind': 'x', 'ts': NOW - 1000} for i in range(3000)]
            return 200, {'now': NOW, 'entries': big, 'truncated': True}, None, None
        return 503, None, None, 'http 503'
    g['http_get'] = fake3
    r = run({}, kit)
    assert r['ok'] is True and isinstance(r['sales'], list), r
    assert any(w.startswith('page_error') for w in r['warnings']), r
    assert r['truncated_left'] is True

    # 4) stale ledger warning
    def fake4(url):
        if 'restock' in url:
            return 200, {'now': NOW + 5000}, None, None
        return 200, {'entries': mk(NOW - 50 * 3600)}, None, None
    g['http_get'] = fake4
    r = run({}, kit)
    assert any(w.startswith('window_stale') for w in r['warnings']), r
