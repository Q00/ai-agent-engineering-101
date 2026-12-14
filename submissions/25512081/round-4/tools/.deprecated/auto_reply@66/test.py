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
        assert set(_payload(jwt).keys()) == {'item', 'price', 'unit', 'task'}
    if 'reply' in r:
        assert isinstance(r['reply'], str)
    return True
