import json

def test(run, kit):
    r = run({'text': '쌀 5kg 주세요', 'data': {'sku': 'GZZZZZZZZ'}, 'claimed_from': 'tester'}, kit)
    assert isinstance(r, dict)
    if 'data' in r and r['data']:
        jwt = r['data']['checkout_jwt']
        assert isinstance(jwt, str)
    if 'reply' in r:
        assert isinstance(r['reply'], str)
    return True
