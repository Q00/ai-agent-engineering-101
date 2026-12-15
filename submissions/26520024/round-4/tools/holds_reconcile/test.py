import json


def test(run, kit):
    _v2(run, kit)


def _old_v1_cases(run, kit):
    # v1 behaviour (duplicates kept, no staleness); no longer called
    g = run.__globals__
    NOW = 2000000000
    inv = [
        {'id': 'u-a', 'sku': 'S1', 'grade': 'A', 'expires_at': NOW + 50000},
        {'id': 'u-b', 'sku': 'S1', 'grade': 'B', 'expires_at': NOW + 50000},
        {'id': 'u-c', 'sku': 'S2', 'grade': 'C', 'expires_at': None},
        {'id': 'u-d', 'sku': 'S2', 'grade': 'A'},
    ]
    res = [
        {'unit': 'u-gone', 'customer': 'k1', 'grade': 'A', 'expires': NOW + 300, 'iat': NOW - 10},
        {'unit': 'u-a', 'customer': 'old', 'grade': 'A', 'expires': NOW + 300, 'iat': NOW - 200},
        {'unit': 'u-a', 'customer': 'new', 'grade': 'A', 'expires': NOW + 500, 'iat': NOW - 50},
        {'unit': 'u-b', 'customer': 'k3', 'grade': 'A', 'expires': NOW + 300, 'iat': NOW - 10},
        {'unit': 'u-c', 'customer': 'k4', 'grade': 'C', 'expires': NOW - 1, 'iat': NOW - 700},
        {'unit': 'u-d', 'customer': 'k5', 'grade': 'A', 'expires': NOW + 100, 'iat': NOW - 5},
    ]
    store = {'raw': json.dumps(res).encode('utf-8'), 'writes': 0}

    def rb():
        return store['raw']

    def wa(obj, expect=None):
        store['writes'] += 1
        store['raw'] = json.dumps(obj).encode('utf-8')

    g['read_bytes'] = rb
    g['write_atomic'] = wa
    g['market_now'] = lambda k: NOW
    g['load_inventory'] = lambda k: (inv, None)
    out = run({}, kit)
    assert out['ok'] is True, out
    for f in ('now', 'live_units', 'kept', 'dropped', 'duplicates_resolved'):
        assert f in out
    reasons = {(d['unit'], d['customer']): d['reason'] for d in out['dropped']}
    assert reasons[('u-gone', 'k1')] == 'unit_missing'
    flags = {(d['unit'], d['customer']): d['reason'] for d in out['flagged']}
    # unexpired duplicate and grade-mismatch holds are kept and flagged
    assert ('u-a', 'old') not in reasons and flags[('u-a', 'old')] == 'duplicate_older_kept'
    assert ('u-b', 'k3') not in reasons and flags[('u-b', 'k3')] == 'grade_mismatch_kept'
    # hold expired one second before market now; the local clock (years earlier) would keep it
    assert reasons[('u-c', 'k4')] == 'hold_expired'
    kept = json.loads(store['raw'])
    assert {(h['unit'], h['customer']) for h in kept} == {('u-a', 'new'), ('u-a', 'old'), ('u-b', 'k3'), ('u-d', 'k5')}
    assert out['duplicates_resolved'] == 0 and out['kept'] == 4
    assert store['writes'] == 1
    # (5) an inventory error leaves the file byte-identical
    before = store['raw']
    g['load_inventory'] = lambda k: (None, 'inventory status 500')
    out2 = run({}, kit)
    assert out2['ok'] is False and out2['written'] is False
    assert store['raw'] == before and store['writes'] == 1
    # dict shape kept
    store['raw'] = json.dumps({'u-a': {'checkout': 'co-1', 'grade': 'A', 'expires': NOW + 10}, 'u-x': {'checkout': 'co-2', 'expires': NOW + 10}}).encode('utf-8')
    g['load_inventory'] = lambda k: (inv, None)
    out3 = run({}, kit)
    assert out3['ok'] and list(json.loads(store['raw']).keys()) == ['u-a']
    # invalid file counts as {}
    store['raw'] = b'{broken'
    out4 = run({}, kit)
    assert out4['ok'] and out4['kept'] == 0
    _more(run, kit, g, inv, NOW)


def _more(run, kit, g, inv, NOW):
    import base64

    def b64(o):
        return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip('=')
    jwt = b64({'alg': 'EIP191'}) + '.' + b64({'unit': 'u-gone', 'item': 'S1'}) + '.sig'
    res = {
        'co-1': {'checkout_jwt': jwt, 'expires': NOW + 100},
        'co-2': {'expires': NOW + 100, 'customer': 'z'},
        'co-3': {'unit_ref': 'u-a', 'expires': NOW + 100},
    }
    st = {'raw': json.dumps(res).encode(), 'writes': 0}
    g['read_bytes'] = lambda: st['raw']

    def wa(obj, expect=None):
        st['writes'] += 1
        st['raw'] = json.dumps(obj).encode()
    g['write_atomic'] = wa
    g['load_inventory'] = lambda k: (inv, None)
    out = run({}, kit)
    assert out['ok'], out
    # unit found through the checkout JWT, then dropped as missing
    assert any(d['unit'] == 'u-gone' and d['reason'] == 'unit_missing' for d in out['dropped'])
    keys = set(json.loads(st['raw']).keys())
    assert keys == {'co-2', 'co-3'}
    assert sum(1 for f in out['flagged'] if f['reason'] == 'no_unit_kept') == 2
    # concurrent change between read and write aborts the write
    base = json.dumps([{'unit': 'u-gone', 'customer': 'q', 'expires': NOW + 100}]).encode()
    changed = json.dumps([{'unit': 'u-gone', 'customer': 'q', 'expires': NOW + 100}, {'unit': 'u-a', 'customer': 'new2', 'expires': NOW + 600}]).encode()
    calls = {'n': 0}
    st2 = {'writes': 0}

    def rb():
        calls['n'] += 1
        return base if calls['n'] == 1 else changed

    def wa2(obj, expect=None):
        st2['writes'] += 1
    g['read_bytes'] = rb
    g['write_atomic'] = wa2
    out2 = run({}, kit)
    assert out2['ok'] is False and out2['written'] is False, out2
    assert st2['writes'] == 0


def _v2(run, kit):
    import base64
    g = run.__globals__
    NOW = 2000000000
    inv = [
        {'id': 'u-a', 'sku': 'S1', 'grade': 'A', 'expires_at': NOW + 50000},
        {'id': 'u-b', 'sku': 'S1', 'grade': 'B', 'expires_at': NOW + 50000},
        {'id': 'u-c', 'sku': 'S2', 'grade': 'C', 'expires_at': None},
        {'id': 'u-d', 'sku': 'S2', 'grade': 'A'},
        {'id': 'u-e', 'sku': 'S2', 'grade': 'A', 'expires_at': NOW - 5},
    ]

    def b64(o):
        return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip('=')
    jwt = b64({'alg': 'EIP191'}) + '.' + b64({'unit': 'u-d', 'item': 'S2', 'iat': NOW - 60}) + '.sig'
    res = {
        'co-old2h': {'unit': 'u-a', 'expires': NOW + 300, 'iat': NOW - 7200},
        'co-5min': {'unit': 'u-c', 'expires': NOW + 5000, 'created': NOW - 300},
        'co-dup-old': {'unit': 'u-b', 'expires': NOW + 600, 'iat': NOW - 100},
        'co-dup-new': {'unit': 'u-b', 'expires': NOW + 600, 'iat': NOW - 50},
        'co-jwt': {'checkout_jwt': jwt, 'expires': NOW + 200},
        'co-nocreated': {'unit': 'u-a', 'expires': NOW + 200},
        'co-gone': {'unit': 'u-zz', 'expires': NOW + 200, 'iat': NOW - 10},
        'co-uexp': {'unit': 'u-e', 'expires': NOW + 200, 'iat': NOW - 10},
        'co-hexp': {'unit': 'u-a', 'expires': NOW, 'iat': NOW - 10},
    }
    st = {'raw': json.dumps(res).encode('utf-8'), 'writes': 0}
    g['read_bytes'] = lambda: st['raw']

    def wa(obj, expect=None):
        st['writes'] += 1
        st['raw'] = json.dumps(obj).encode('utf-8')
    g['write_atomic'] = wa
    g['market_now'] = lambda k: NOW
    g['load_inventory'] = lambda k: (inv, None)
    out = run({}, kit)
    assert out['ok'] is True, out
    for f in ('ok', 'kept', 'dropped', 'now'):
        assert f in out
    assert out['now'] == NOW
    for d in out['dropped']:
        assert set(['checkout_id', 'unit', 'reason']) <= set(d)
    r = {d['checkout_id']: d['reason'] for d in out['dropped']}
    # case 1: 2 h old hold on a live unit -> hold_stale
    assert r['co-old2h'] == 'hold_stale'
    assert r['co-nocreated'] == 'hold_stale'
    assert r['co-gone'] == 'unit_missing'
    assert r['co-uexp'] == 'unit_expired'
    assert r['co-hexp'] == 'hold_expired'
    # case 3: of two holds on one unit only the newer stays
    assert r['co-dup-old'] == 'duplicate'
    kept = json.loads(st['raw'])
    assert set(kept) == {'co-5min', 'co-dup-new', 'co-jwt'}, kept
    assert out['kept'] == 3
    # case 2: 5 min hold kept, expiry capped at created + 900
    assert kept['co-5min']['expires'] <= NOW - 300 + 900
    assert kept['co-jwt']['expires'] <= NOW - 60 + 900
    assert st['writes'] == 1
    # case 4: inventory failure leaves the file unchanged
    before = st['raw']
    g['load_inventory'] = lambda k: (None, 'inventory status 500')
    out2 = run({}, kit)
    assert out2['ok'] is False and out2['written'] is False
    assert st['raw'] == before and st['writes'] == 1
    # missing / invalid file counts as {}
    g['load_inventory'] = lambda k: (inv, None)
    st['raw'] = b'{broken'
    out3 = run({}, kit)
    assert out3['ok'] and out3['kept'] == 0
