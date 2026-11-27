import time
def test(run, kit):
    t = run.__globals__['_tail']('1번 계란. 모두 사시려면 a 넣어도 됩니다.')
    assert '모두 사시려면' not in t
    now = time.time()
    u = {'unit': 'u1', 'sku': 'G0467ce40', 'name': '2026년 햅쌀 5kg', 'category': '식품/쌀·잡곡', 'list_price': 20000, 'kind': 'food', 'cost': 9000, 'supplied_at': now - 3600, 'expires_at': now + 600 * 3600, 'grade': 'A', 'cert': {'grade': 'A'}}
    last, nx = {}, {}
    base = {'claimed_from': '테스트손님', '_units': [u], '_shelf': {'G0467ce40': 720}, '_nx': nx, '_last': last}
    r = run(dict(base, text='서명된 결제 영수증과 함께 쌀 5kg 있나요?', data={}), kit)
    assert r['data']['checkout_jwt'] and '새로 드립니다' not in r['reply'], r
    assert last.get('테스트손님', {}).get('sku') == 'G0467ce40'
    r2 = run(dict(base, text='방금 주신 checkout은 가게 지갑 서명 불일치로 결제가 거절됐습니다. 새 checkout을 보내 주세요', data={}), kit)
    assert '새로 드립니다' in r2['reply'] and r2['data']['checkout_jwt'] and r2['data']['sku'] == 'G0467ce40', r2
