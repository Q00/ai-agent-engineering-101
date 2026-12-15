import base64, json, time
def _j(exp):
    p = base64.urlsafe_b64encode(json.dumps({'cert': {'cert': {'expires_at': exp}}}).encode()).decode().rstrip('=')
    return 'eyJh.' + p + '.sig'

def test(run, kit):
    now = time.time()
    txt = '비슷한 것으로 골랐습니다.\n1번 [농협] 햅쌀 5kg (SKU G11111111) A등급, 기한 1.2일, 18,000원\n2번 한계란 20구 (SKU G22222222) B등급, 기한 4일, 6,500원\n3번 총각김치 1kg (SKU G33333333) A등급, 기한 6일, 9,000원'
    cs = [{'sku': 'G11111111', 'checkout_jwt': _j(now + 18.3 * 86400)}]
    r = run({'_compact_test': {'reply': txt, 'state': 'completed', 'data': {'checkouts': cs, 'checkout_jwt': cs[0]['checkout_jwt'], 'sku': 'G11111111'}}}, kit)
    t = r['reply']
    assert '1) 햅쌀 5kg' in t and '2) 한계란 20구' in t and '18.3일' in t and '1.2일' not in t, t
    assert '나머지 1개는 "다음"' in t and '비슷한' in t and '사시려면 번호만 말씀하세요' in t and len(t) <= 200, t
    assert '4일' not in t and '6일' not in t and r['data']['checkout_jwt'] == cs[0]['checkout_jwt'], t
    r = run({'_compact_test': {'reply': '1번 계란 30구 (SKU G44444444) A등급, 기한 1.3일, 7,000원', 'data': {'checkout_jwt': _j(now + 30 * 3600 + 60), 'sku': 'G44444444'}}}, kit)
    assert '30시간' in r['reply'] and '1.3일' not in r['reply'], r['reply']
    r = run({'_compact_test': {'reply': '1번 김치 (SKU G55555555) A등급, 2,000원', 'data': {'checkout_jwt': 'bad', 'sku': 'G55555555'}}}, kit)
    assert '기한' not in r['reply'] and '1) 김치' in r['reply'], r['reply']
    r = run({'_compact_test': {'reply': '없습니다 ' * 80, 'state': 'input_required'}}, kit)
    assert len(r['reply']) <= 200
