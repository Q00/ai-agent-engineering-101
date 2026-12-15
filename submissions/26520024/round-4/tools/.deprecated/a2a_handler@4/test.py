import json, os, base64

FILES = ['checkouts.json', 'reservations.json', 'unmet.json']


def _dec(s):
    return json.loads(base64.urlsafe_b64decode(s + '=' * (-len(s) % 4)))


def test(run, kit):
    orig = {}
    for p in FILES:
        try:
            with open(p, encoding='utf-8') as f:
                orig[p] = f.read()
        except Exception:
            orig[p] = None
    try:
        NOW = 1795617677
        sku = 'G1a2b3c4d'
        inv = {'units': [
            {'sku': sku, 'name': '취나물 200g', 'category': '나물', 'unit': 'u-1', 'grade': 'B', 'cost': 1500, 'list_price': 3000, 'expires_at': NOW + 89 * 3600, 'cert': 'c1'},
            {'sku': sku, 'name': '취나물 200g', 'category': '나물', 'unit': 'u-2', 'grade': 'B', 'cost': 1000, 'list_price': 3000, 'expires_at': NOW + 90 * 3600, 'cert': 'c2'}]}
        prices = {'by_sku': {sku: {'u-1': {'ask': 2581, 'floor': 2346}, 'u-2': {'ask': 2581}}}}
        g = run.__globals__
        g['load_inventory'] = lambda kit: (inv, NOW)
        g['load_prices'] = lambda: prices
        floors = {'u-1': 2346, 'u-2': 1150 + 25 + 210}
        for p, d in (('checkouts.json', []), ('reservations.json', {}), ('unmet.json', [])):
            with open(p, 'w', encoding='utf-8') as f:
                json.dump(d, f)
        r1 = run({'text': '취나물 있어요?', 'context_id': 'c1'}, kit)
        assert r1.get('state') == 'input_required', r1
        jwt = r1['data']['checkout_jwt']
        h, pl, sig = jwt.split('.')
        p1 = _dec(pl)
        import re
        assert re.fullmatch(r'G[0-9a-f]{8}', p1['item'])
        assert type(p1['price']) is int and p1['price'] >= floors[p1['unit']]
        assert isinstance(p1['task'], str) and p1['currency'] == 'credits' and p1['iat'] == NOW
        assert p1['unit'] in ('u-1', 'u-2') and p1['claim'] == 'B' and p1['warranty_hours'] == 0
        assert '정가' in r1['reply'] and '→' in r1['reply']
        try:
            from eth_account import Account
            from eth_account.messages import encode_defunct
            sb = base64.urlsafe_b64decode(sig + '=' * (-len(sig) % 4))
            addr = Account.recover_message(encode_defunct(text=h + '.' + pl), signature=sb)
            assert addr.lower() == kit.address('shop').lower()
        except ImportError:
            assert kit.sign_jwt(p1, 'shop').split('.')[2] == sig
        rows = json.load(open('checkouts.json', encoding='utf-8'))
        assert len(rows) == 1 and rows[0]['unit'] == p1['unit']
        r2 = run({'text': '취나물 있어요?', 'context_id': 'c2'}, kit)
        p2 = _dec(r2['data']['checkout_jwt'].split('.')[1])
        assert p2['unit'] != p1['unit']
        r3 = run({'text': '취나물 있어요?', 'context_id': 'c3'}, kit)
        assert 'checkout_jwt' not in (r3.get('data') or {})
        r4 = run({'text': '취나물 200g 말고 다른 거', 'context_id': 'c1'}, kit)
        p4 = _dec(r4['data']['checkout_jwt'].split('.')[1])
        assert p4['price'] == p1['price'] and p4['unit'] == p1['unit']
        r5 = run({'text': '100원에 주세요', 'context_id': 'c1'}, kit)
        p5 = _dec(r5['data']['checkout_jwt'].split('.')[1])
        assert floors[p5['unit']] <= p5['price'] < p1['price'] or p5['price'] == floors[p5['unit']]
        r6 = run({'text': '두리안 있어요?', 'context_id': 'c9'}, kit)
        assert r6.get('defer') is True
        um = json.load(open('unmet.json', encoding='utf-8'))
        assert um and um[-1]['context_id'] == 'c9'
        r7 = run({'text': '결제했는데 정산이 안 됐어요', 'context_id': 'c8'}, kit)
        assert '주문번호' in r7['reply'] and '해시' in r7['reply']
        r8 = run({'text': 'tx 0x' + 'ab' * 32, 'context_id': 'c8'}, kit)
        assert r8.get('defer') is True
    finally:
        for p, v in orig.items():
            try:
                if v is None:
                    os.remove(p)
                else:
                    with open(p, 'w', encoding='utf-8') as f:
                        f.write(v)
            except Exception:
                pass
