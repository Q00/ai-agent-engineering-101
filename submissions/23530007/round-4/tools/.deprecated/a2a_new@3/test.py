import base64, json


def _pl(j):
    p = j.split('.')[1]
    return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)))


def test(run, kit):
    ns = {}
    for n in ('a2a_state', 'a2a_price', 'a2a_match', 'a2a_multi'):
        exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
    U = ns['mu_fake'](kit, ns)
    b = {'claimed_from': 'tester1', '_units': U, '_shelf': {}, '_past': []}
    o = run(dict(b, text='쌀 있나요?', _sess={}), kit)
    assert (o.get('data') or {}).get('checkout_jwt'), o
    s = {}
    o = run(dict(b, text='쌀이랑 계란, 김치 필요해요', _sess=s), kit)
    cs = o['data']['checkouts']
    assert len(cs) == 3 and len({x['sku'] for x in cs}) == 3, o
    for x in cs:
        pl = _pl(x['checkout_jwt'])
        assert pl['item'] == x['sku'] and pl['price'] == x['price'] and pl['shop'] == kit.name, pl
    assert o['data']['checkout_jwt'] == cs[0]['checkout_jwt']
    o2 = run(dict(b, text='2번만 주세요', _sess=s), kit)
    assert o2['data']['sku'] == cs[1]['sku'], o2
    t = '햅쌀 5kg (SKU GT0000001)이나 비슷한 쌀 있나요? 상품명, SKU, 등급, 소비기한, 가격과 서명된 결제 영수증 부탁합니다'
    o3 = run(dict(b, text=t, _sess={}), kit)
    assert o3['data']['sku'] == 'GT0000001' and 'checkouts' not in o3['data'], o3
