def test(run, kit):
    assert run({'op': 'view', 'binding': {}, 'at': 0}, kit) == {'status': 'UNKNOWN', 'paid_count': 0, 'decision': 'RECONCILE'}
    b = {'shop': 'fixture:selftest-shop', 'order': 'fixture:selftest-order', 'sku': 'fixture:selftest-sku', 'unit': 'fixture:selftest-unit', 'checkout_hash': 'fixture:selftest-checkout', 'conditions': {'grade': 'selftest', 'warranty': 0}}
    e = dict(b, source_ref='fixture:selftest', event_time=1, observed_time=2, status='PAYMENT_PENDING')
    run({'op': 'ingest', 'event': e}, kit)
    run({'op': 'ingest', 'event': e}, kit)
    assert run({'op': 'view', 'binding': b, 'at': 2}, kit) == {'status': 'PAYMENT_PENDING', 'paid_count': 0, 'decision': 'RECONCILE'}
    assert run({'op': 'view', 'binding': b, 'at': 1}, kit)['status'] == 'UNKNOWN'
    try:
        run({'op': 'ingest', 'event': dict(e, status='REFUSED')}, kit)
        assert False, 'conflict accepted'
    except ValueError:
        pass
    assert run({'op': 'view', 'binding': b, 'at': 2}, kit)['status'] == 'PAYMENT_PENDING'
    other = dict(b, unit='fixture:selftest-other-unit')
    assert run({'op': 'view', 'binding': other, 'at': 2}, kit)['status'] == 'UNKNOWN'
    u = dict(b, source_ref='fixture:selftest-unknown', event_time=3, observed_time=4, status='UNKNOWN')
    run({'op': 'ingest', 'event': u}, kit)
    assert run({'op': 'view', 'binding': b, 'at': 4}, kit)['status'] == 'UNKNOWN'
    s = dict(b, source_ref='fixture:selftest-settled', event_time=5, observed_time=7, status='SETTLED')
    run({'op': 'ingest', 'event': s}, kit)
    assert run({'op': 'view', 'binding': b, 'at': 6}, kit)['status'] == 'UNKNOWN'
    assert run({'op': 'view', 'binding': b, 'at': 7}, kit) == {'status': 'SETTLED', 'paid_count': 1, 'decision': 'NO_RESEND'}
    r = dict(b, source_ref='fixture:selftest-late-quote', event_time=8, observed_time=8, status='QUOTED')
    run({'op': 'ingest', 'event': r}, kit)
    assert run({'op': 'view', 'binding': b, 'at': 8}, kit) == {'status': 'SETTLED', 'paid_count': 1, 'decision': 'NO_RESEND'}
