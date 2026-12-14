import json

def test(run, kit):
    r = run({'override': {'TESTSKU': 1234}, 'median': {'TESTSKU': 2000}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['dry'] is True
    assert r['prices']['override']['TESTSKU'] == 1234
    assert r['prices']['median']['TESTSKU'] == 2000
    r2 = run({'override': {'TESTSKU': None}, 'dry': True}, kit)
    assert 'TESTSKU' not in r2['prices']['override']
    return True
