def test(run, kit):
    import os

    # remove storage file if exists to isolate tests
    if os.path.exists('fixture-memory.json'):
        os.remove('fixture-memory.json')

    # Test ingest with a new event
    test_event = {
        'source_ref': 'fixture:selftest:1',
        'event_time': 1,
        'observed_time': 1,
        'status': 'QUOTED',
        'shop': 'fixture:shop-A',
        'order': 'fixture:order-A',
        'sku': 'fixture:SKU',
        'unit': 'fixture:unit-A',
        'checkout_hash': 'fixture:checkout-A',
        'conditions': {'grade': 'A', 'warranty': 0},
        'reason': 'selftest',
        'amount': 50
    }

    r = run({'op': 'ingest', 'event': test_event}, kit)
    assert r == {}

    # Viewing right after ingestion
    r = run({'op': 'view', 'binding': {
            'shop': 'fixture:shop-A',
            'order': 'fixture:order-A',
            'sku': 'fixture:SKU',
            'unit': 'fixture:unit-A',
            'checkout_hash': 'fixture:checkout-A',
            'conditions': {'grade': 'A', 'warranty': 0}
        }, 'at': 10}, kit)
    assert isinstance(r.get('paid_count'), int)
    assert r.get('decision') in ['NO_RESEND', 'RECONCILE', 'WAIT']
    assert r.get('status') in ['QUOTED', 'AGREED', 'PAYMENT_PENDING', 'REFUSED', 'PENDING', 'UNKNOWN', 'SETTLED']

    # Re-ingest same event no-op
    r2 = run({'op': 'ingest', 'event': test_event}, kit)
    assert r2 == {}

    # Ingest conflicting event same source_ref
    conflict = test_event.copy()
    conflict['amount'] = 999
    raised = False
    try:
        run({'op': 'ingest', 'event': conflict}, kit)
    except ValueError:
        raised = True
    assert raised

    # Corrupt JSON file causes error
    with open('fixture-memory.json', 'w', encoding='utf-8') as f:
        f.write('{corrupt json}')
    raised = False
    try:
        run({'op': 'view', 'binding': test_event, 'at': 10}, kit)
    except ValueError:
        raised = True
    assert raised

    # Remove file and re-ingest
    os.remove('fixture-memory.json')
    r3 = run({'op': 'ingest', 'event': test_event}, kit)
    assert r3 == {}

    # View with empty binding and at=0 returns UNKNOWN + RECONCILE
    r4 = run({'op': 'view', 'binding': {}, 'at': 0}, kit)
    assert r4.get('status') == 'UNKNOWN'
    assert r4.get('decision') == 'RECONCILE'
    assert r4.get('paid_count') == 0

    return True
