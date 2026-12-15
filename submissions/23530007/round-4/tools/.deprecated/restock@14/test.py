import time
def test(run, kit):
    assert run({'_gate': {'units': 10, 'shelf_target': 50, 'scost': 100, 'cap': 50, 'ceil': 1000}}, kit)['gate'] == 'go'
    now = time.time()
    good = {'expires_at': now + 40 * 3600, 'grade': 'A'}; short = {'expires_at': now + 3600, 'grade': 'C'}
    assert run({'_v': {'units': [good, good, good, short], 'kind': 'food', 'shh': 48}}, kit)['v'] == 'ok'
    assert run({'_v': {'units': [good, good, short, short], 'kind': 'food', 'shh': 48}}, kit)['v'] == 'expiry'
    assert run({'_v': {'units': [good, short], 'kind': 'food', 'shh': 48}}, kit)['v'] == 'expiry'
    assert run({'_v': {'units': [{'grade': 'C'}], 'kind': 'goods', 'shh': 0}}, kit)['v'] == 'grade'
    r = run({}, kit)
    assert r.get('test') is True
