import json,time
def test(f,k):
    u=dict(unit='h3',sku='H',name='사과',grade='B',cost=900,list_price=3000)
    w=dict(u,unit='h6',sku='S',name='국내산 시금치',grade='C',cost=500)
    a=dict(claimed_from='E',_voc='삼겹살 찌개 반찬',_inventory=[*[dict(u,unit='h9'+c,sku='G0467ce40',name='2026년 햅쌀 씻어나온쌀 5kg 상등급') for c in 'abc'],dict(u,unit='h8',sku='E',name='무항생제 유정란 계란 20구'),u,dict(u,unit='h2',expires_at=time.time()+7200),w,dict(w,unit='h7',grade='A')])
    def F(t,**x):
        return f(dict(a,text=t,**x),k)
    r=F('사과 있어요?')
    assert r['reply'].startswith('사과 B등급(') and '임박 특가 1,050원' in r['reply'] and json.loads(open('test_ledger.jsonl').read().splitlines()[-1])['jwt']==r['data']['checkout_jwt']
    assert F('사과 주세요. 확인 전에는 결제하지 않겠습니다')['data']==r['data']
    assert F('이건 안 살게요').get('defer') and F('사과 A등급 있어요?').get('defer') and F('구워 먹을 삼겹살').get('defer')
    assert '임박 특가' not in F('사과 있어요?',claimed_from='Q',history=[{'them':'임박한 건 안 사요'}])['reply']
    assert '1,050크레딧' in F('사과 떨이 있어요?',claimed_from='P')['reply']
    assert '4,250크레딧' in F('A등급 시금치',claimed_from='N',_med={'S':[5000,9]})['reply']
    assert '12,800크레딧' in F('햅쌀 있어요?',claimed_from='R',_med={'G0467ce40':[16000,9]})['reply']
    assert '씻어나온쌀' in F('쌀 5kg 있어요?',claimed_from='S')['reply'] and '씻어나온쌀' in F('씻어나온 햅쌀 있나요',claimed_from='T')['reply']
    assert F('찹쌀 1kg 주세요',claimed_from='U').get('defer') and F('쌀은 필요 없어요, 계란 주세요',claimed_from='V')['reply'].startswith('무항생제')
    for c in 'QPNRSTUV':
        F('안 살게요',claimed_from=c)
