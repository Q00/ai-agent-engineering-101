import base64, json

def decode_jwt_payload(tok):
    parts = tok.split('.')
    assert len(parts) == 3
    p = parts[1] + '=' * (-len(parts[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(p).decode('utf8'))

def test(run, kit):
    r1 = run({'text': '코나 커피 재고 있나요?'}, kit)
    assert 'UCC 하와이 코나 커피' in r1['reply'] and 'B등급' in r1['reply'] and 'A등급' in r1['reply']
    r2 = run({'text': '코나 커피 B등급 5645원 결제서 보내주세요', 'task_id': 't123'}, kit)
    assert 'data' in r2 and 'checkout_jwt' in r2['data']
    p = decode_jwt_payload(r2['data']['checkout_jwt'])
    assert p['shop'] == kit.name and p['shop_url'] == kit.shop_url
    assert p['item'] == 'G00c60e91' and p['price'] == 5645 and p['unit'] == 'u1'
    assert p['task'] == 't123' and p['currency'] == 'credits' and isinstance(p['iat'], int)
    assert p['cert'] == {'id': 'c1'} and p['claim'] == 'B' and p['id'].startswith('chk_')
    r3 = run({'text': '우유 소포장 있나요?'}, kit)
    assert '없습니다' in r3['reply']
