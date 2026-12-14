def test(run, kit):
    assert run({}, kit) == {'error': 'bad order'}
    assert run({'order': '../x'}, kit) == {'error': 'bad order'}
    bad = run({'order': 'o-000000000000', 'settle_seq': 23787, 'broken_seq': 24950}, kit)
    assert bad['sent'] is False and 'not found' in bad['error']
    r = run({'order': 'o-48174c31b147', 'settle_seq': 23787, 'broken_seq': 24950, 'dry': False}, kit)
    assert r['sent'] is False
    assert r.get('credits') == 87.0 or 'already paid' in r['error'], r
