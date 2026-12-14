def test(run, kit):
    import json
    r = run({'text': '계란 있나요? 등급과 소비기한, 가격 알려주세요', 'claimed_from': 'test-0000'}, kit)
    try:
        h = json.load(open('customers/_held.json'))
        json.dump({k: v for k, v in h.items() if v.get('who') != 'test-0000'}, open('customers/_held.json', 'w'))
    except Exception:
        pass
    assert isinstance(r, dict) and isinstance(r.get('text'), str) and r['text']
    d = r.get('data')
    if d:
        assert set(d) == {'checkout_jwt', 'checkout_jwts'}
        assert d['checkout_jwts'] and d['checkout_jwt'] == d['checkout_jwts'][0]
