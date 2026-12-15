import json

def test(run, kit):
    r = json.loads(run({'op': 'tune', 'price_factor': 0.5}, kit))
    assert r.get('ok') is False
    r = json.loads(run({'op': 'tune', 'price_factor': 1.2}, kit))
    assert r.get('ok') is False
    r = json.loads(run({'op': 'tune', 'price_factor': 0.95}, kit))
    assert r.get('ok') is True
    r = json.loads(run({'op': 'add', 'entry': {'problem': 'test'}}, kit))
    assert r.get('ok') is True
    r = json.loads(run({'op': 'read'}, kit))
    assert 'last' in r and 'tuning' in r
    r = json.loads(run({'op': 'add', 'entry': {'x': 'a' * 2500}}, kit))
    assert r.get('ok') is False
    return True
