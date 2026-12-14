import json

def test(run, kit):
    assert run({}, kit) == {'error': 'bad order'}
    assert run({'order': '../x'}, kit) == {'error': 'bad order'}
    o = 'o-48174c31b147'
    def blk(*recs):
        return run({'order': o, 'lines': [json.dumps(dict({'order': o}, **x)) + '\n' for x in recs]}, kit)['blocked']
    pend = {'state': 'pending'}
    bad_to = {'state': 'unclear', 'error': "TypeError: Transaction had invalid fields: {'to': '0x'}"}
    assert blk() is False
    assert blk({'order': 'o-000000000000', 'state': 'paid'}) is False
    assert blk(pend) is True
    assert blk(pend, {'state': 'paid'}) is True
    assert blk(pend, {'state': 'unclear', 'error': 'ReadTimeout'}) is True
    assert blk(pend, bad_to) is False
    assert blk(pend, bad_to, pend) is True
    assert blk(pend, {'state': 'paid'}, bad_to) is True
    bad = run({'order': 'o-000000000000', 'settle_seq': 23787, 'broken_seq': 24950}, kit)
    assert bad['sent'] is False and 'not found' in bad['error']
    r = run({'order': o, 'settle_seq': 23787, 'broken_seq': 24950, 'dry': False}, kit)
    assert r['sent'] is False
    if 'error' in r:
        assert 'already paid' in r['error'], r
    else:
        assert r['credits'] == 87.0 and r['to'] == '0xD175f62E1342d79943BED0CF081D9fBfD9eA5Ed1', r
