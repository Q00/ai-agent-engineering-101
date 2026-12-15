import time

def _units():
    e = time.time() + 3000 * 3600
    return [
        {'unit': 'u1', 'sku': 'G00c60e91', 'name': 'UCC 하와이 코나 커피 100g', 'grade': 'B', 'cost': 3000, 'list_price': 5000, 'expires_at': e},
        {'unit': 'u2', 'sku': 'Ge7c7a1f6', 'name': '크리넥스 3겹 24롤 화장지', 'grade': 'B', 'cost': 9000, 'list_price': 14000, 'expires_at': e},
        {'unit': 'u3', 'sku': 'G08f8a849', 'name': '새청무쌀 5kg', 'grade': 'B', 'cost': 8000, 'list_price': 12000, 'expires_at': e},
    ]

def _skus(out):
    return [c['item'] for c in (out.get('data') or {}).get('checkouts', [])]

def test(run, kit):
    o = run({'text': '커피 있나요?', 'claimed_from': 't1', '_units': _units(), '_buyers': {}}, kit)
    assert _skus(o) == ['G00c60e91'], o
    o = run({'text': '휴지 파세요?', 'claimed_from': 't2', '_units': _units(), '_buyers': {}}, kit)
    assert _skus(o) == ['Ge7c7a1f6'], o
    o = run({'text': '세탁세제 있나요?', 'claimed_from': 't3', '_units': _units(), '_buyers': {}}, kit)
    assert _skus(o) == [], o
    assert o.get('state') == 'completed'
