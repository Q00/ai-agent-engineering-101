import base64, json, time
def _j(exp):
    p = base64.urlsafe_b64encode(json.dumps({'cert': {'cert': {'expires_at': exp}}}).encode()).decode().rstrip('=')
    return 'eyJh.' + p + '.sig'

def test(run, kit):
    now = time.time()
    J = _j(now + 2.8 * 86400)
    eg = '1번 계란 30구 (SKU G44444444) B등급, 기한 2일 남음, 8,020원\n2번 계란 30구 (SKU G44444444) C등급, 기한 40시간 남음, 6,530원'
    t = run({'_compact_test': {'reply': eg, 'data': {'checkouts': [{'sku': 'G44444444', 'checkout_jwt': J}, {'sku': 'G44444444', 'checkout_jwt': J}]}}}, kit)['reply']
    assert '기한 2일' in t and '기한 40시간' in t and '2.8일' not in t and len(t) <= 200, t
    th = '비슷한 것으로 골랐습니다.\n1번 [농협] 햅쌀 5kg (SKU G11111111) A등급, 기한 9일 남음, 18,000원\n2번 한계란 20구 (SKU G22222222) B등급, 기한 4일 남음, 6,500원\n3번 총각김치 1kg (SKU G33333333) A등급, 기한 6일 남음, 9,000원'
    cs = [{'sku': 'G1111111%d' % i, 'checkout_jwt': J} for i in range(3)]
    r = run({'_compact_test': {'reply': th, 'data': {'checkouts': cs}}}, kit)
    t = r['reply']
    assert '주문서 3개를 함께' in t and '다음' not in t and '1) 햅쌀 5kg' in t and '비슷한' in t and len(t) <= 200, t
    assert r['data']['checkouts'] == cs, r
    q = th + '\n4번 두부 (SKU G55555555) A등급, 기한 20시간 남음, 2,500원\n5번 우유 (SKU G66666666) A등급, 기한 3일 남음, 2,900원 5번부터는 "다음"이라고 하시면 드립니다.'
    t = run({'_compact_test': {'reply': q, 'data': {'checkouts': cs + [cs[0]]}}}, kit)['reply']
    assert '"다음"이라고만 하시면 다음 주문서를' in t and '주문서 4개' not in t and len(t) <= 200, t
    re1 = {'reply': '3번부터 주문서입니다.', 'data': {'checkouts': [{'sku': 'G1', 'name': '계란', 'grade': 'B', 'price': 8020, 'checkout_jwt': _j(now + 30 * 3600 + 60)}]}}
    t = run({'_compact_test': re1}, kit)['reply']
    assert '30시간' in t and '1) 계란' in t and len(t) <= 200, t
    t = run({'_compact_test': {'reply': '없습니다 ' * 80, 'state': 'input_required'}}, kit)['reply']
    assert len(t) <= 200, t
