import json, time
def test(f, k):
    u = dict(unit='h3', sku='H', name='사과', grade='B', cost=900, list_price=3000)
    v = dict(u, unit='h4', sku='K', name='총각김치')
    w = dict(u, unit='h6', sku='S', name='국내산 시금치 소비기한 3일', grade='C', cost=500)
    e = [dict(u, unit='h' + i, sku=s, name=m) for i, s, m in [('8', 'E', '잘구워진 구운계란'), ('9', 'F', '무항생제 유정란'), ('1', 'B', '국내산 부추 1kg/ 아삭한')]]
    a = dict(claimed_from='E', _voc='삼겹살 앞다리살 찌개 반찬', _inventory=[u, dict(u, unit='h2', expires_at=time.time() + 7200), v, dict(v, unit='h5', sku='J', name='배추김치'), w, dict(w, unit='h7', grade='A')] + e)
    def F(t, **x):
        return f(dict(a, text=t, **x), k)
    def D(t):
        assert F(t).get('defer')
    def Y(t, s, **x):
        assert s in F(t, **x)['reply']
    D('소비기한 알려주세요')
    r = F('사과 있어요?')
    assert r['reply'].startswith('사과 B등급(') and '임박 특가 300원' in r['reply'] and json.loads(open('test_ledger.jsonl').read().splitlines()[-1])['jwt'] == r['data']['checkout_jwt']
    assert F('사과 주세요. 확인 전에는 결제하지 않겠습니다')['data'] == r['data']
    D('이건 안 살게요')
    assert 'E' not in [x.get('ck') for x in json.load(open('test_state.json'))['reserved'].values()]
    Y('A등급 시금치', 'A등급')
    D('사과 A등급 있어요?')
    Y('사과 있어요?', '4,850크레딧', claimed_from='M', _med={'H': [5000, 9]})
    F('안 살게요', claimed_from='M')
    Y('사과 떨이 있어요?', '300크레딧', claimed_from='P')
    F('안 살게요', claimed_from='P')
    assert '임박 특가' not in F('사과 있어요?', claimed_from='Q', history=[{'them': '임박한 건 안 사요'}])['reply']
    F('안 살게요', claimed_from='Q')
    Y('김치 주세요? 총각김치 말고', '배추김치')
    for s in ['우유 있어요?', '구워 먹을 삼겹살', '무항생제 앞다리살']:
        D(s)
    Y('찌개와 반찬에 쓸 부추 1kg', '부추')
    Y('A등급 시금치', '5,000크레딧', claimed_from='N', _med={'S': [5000, 9]})
    F('안 살게요', claimed_from='N')
