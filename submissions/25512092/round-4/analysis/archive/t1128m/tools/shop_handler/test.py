import json,time
def test(f,k):
    u=dict(unit='h3',sku='H',name='사과',grade='B',cost=900,list_price=3000)
    w=dict(u,unit='h6',sku='S',name='국내산 시금치',grade='C',cost=500)
    a=dict(claimed_from='E',_voc='삼겹살 찌개 반찬',_inventory=[u,dict(u,unit='h2',expires_at=time.time()+7200),w,dict(w,unit='h7',grade='A')])
    def F(t,**x):
        return f(dict(a,text=t,**x),k)
    r=F('사과 있어요?')
    assert r['reply'].startswith('사과 B등급(') and '임박 특가 300원' in r['reply'] and json.loads(open('test_ledger.jsonl').read().splitlines()[-1])['jwt']==r['data']['checkout_jwt']
    assert F('사과 주세요. 확인 전에는 결제하지 않겠습니다')['data']==r['data']
    assert F('이건 안 살게요').get('defer') and F('사과 A등급 있어요?').get('defer') and F('구워 먹을 삼겹살').get('defer')
    assert '임박 특가' not in F('사과 있어요?',claimed_from='Q',history=[{'them':'임박한 건 안 사요'}])['reply']
    assert '300크레딧' in F('사과 떨이 있어요?',claimed_from='P')['reply']
    assert '5,000크레딧' in F('A등급 시금치',claimed_from='N',_med={'S':[5000,9]})['reply']
    t=time.time()
    G=dict(claimed_from='R',_voc='시금치',_cn=['몽베스트 생수 2L'],_inventory=[dict(unit='r1',sku='R5',name='햅쌀 5kg',grade='C',cost=12000,list_price=22900,expires_at=t+129600),dict(unit='n1',sku='NM',name='[반찬천국] 취나물',grade='B',cost=2000,list_price=3950),dict(unit='w1',sku='WT',name='풀무원 생수 500mL',grade='B',cost=4000,list_price=9000),dict(unit='c1',sku='CF',name='드립백커피',grade='B',cost=9000,list_price=26900)])
    def H(x,c,**z):
        r=F(x,**dict(G,claimed_from=c,**z))
        F('안 살게요',**dict(G,claimed_from=c))
        return r
    assert '14,223크레딧' in H('쌀 있어요?','R1')['reply'] and '13,541크레딧' in H('쌀 있어요?','R2',_med={'C:R5':[13960,9]})['reply']
    assert H('시금치나 나물 있나요?','R3')['reply'].startswith('[반찬') and H('쌀은 필요하지 않아요. 나물 있어요?','R4')['reply'].startswith('[반찬')
    assert H('몽베스트 생수 있어요?','R5').get('defer') and H('생수 있어요?','R6')['reply'].startswith('풀무원')
    assert H('커피 5천 원 안팎으로 있어요?','R7').get('defer') and H('커피 있어요?','R8')['reply'].startswith('드립')
    for c in 'QPN':
        F('안 살게요',claimed_from=c)
