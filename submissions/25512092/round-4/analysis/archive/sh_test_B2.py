import json, time
def test(f, k):
    u = dict(unit='h3', sku='H', name='사과', grade='B', cost=900, list_price=3000)
    w = dict(u, unit='h6', sku='S', name='국내산 시금치', grade='C', cost=500)
    a = dict(claimed_from='E', _voc='삼겹살 찌개 반찬', _inventory=[u, dict(u, unit='h2', expires_at=time.time() + 7200), w, dict(w, unit='h7', grade='A')])
    def F(t, **x):
        return f(dict(a, text=t, **x), k)
    def Y(t, s, **x):
        assert s in F(t, **x)['reply']
    r = F('사과 있어요?')
    assert r['reply'].startswith('사과 B등급(') and '임박 특가 300원' in r['reply'] and json.loads(open('test_ledger.jsonl').read().splitlines()[-1])['jwt'] == r['data']['checkout_jwt']
    assert F('사과 주세요. 확인 전에는 결제하지 않겠습니다')['data'] == r['data']
    assert F('이건 안 살게요').get('defer') and F('사과 A등급 있어요?').get('defer') and F('구워 먹을 삼겹살').get('defer')
    assert '임박 특가' not in F('사과 있어요?', claimed_from='Q', history=[{'them': '임박한 건 안 사요'}])['reply']
    F('안 살게요', claimed_from='Q')
    Y('사과 떨이 있어요?', '300크레딧', claimed_from='P')
    Y('A등급 시금치', '5,000크레딧', claimed_from='N', _med={'S': [5000, 9]})
    for c in 'PN':
        F('안 살게요', claimed_from=c)
