import json, base64

def _payload(jwt):
    p = jwt.split('.')[1]
    p += '=' * (-len(p) % 4)
    return json.loads(base64.urlsafe_b64decode(p.encode()).decode())

def test(run, kit):
    r = run({'text': '쌀 5kg 주세요', 'data': {'sku': 'GZZZZZZZZ'}, 'claimed_from': 'tester'}, kit)
    assert isinstance(r, dict)
    if r.get('data'):
        jwt = r['data']['checkout_jwt']
        assert isinstance(jwt, str)
        pl = _payload(jwt)
        assert set(pl.keys()) == {'item', 'price', 'unit', 'task'}
        assert isinstance(pl['task'], str)
    if 'reply' in r:
        assert isinstance(r['reply'], str)
    return True
