def test(run, kit):
    r = run({'_top': 100}, kit)
    assert 'plan' in r and 'mkt_top10' in r, r
    assert isinstance(r['mkt_top10'], list)
    for p in r['plan']:
        assert 1 <= p[1] <= 8, p
    mk = [p for p in r['plan'] if str(p[2]).startswith('mkt3h')]
    if mk:
        assert r['plan'][0][2].startswith('mkt3h'), r['plan'][:3]
    return True
