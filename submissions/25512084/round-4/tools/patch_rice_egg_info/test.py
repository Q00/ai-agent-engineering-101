import re

def test(run,kit):
    calls=[]
    def prior(a,k):
        if not a['text'].endswith('결제서는 필요 없습니다.'):return {'reply':'legacy'}
        calls.append(a['text'])
        try:k.sign_jwt({},'shop')
        except RuntimeError:pass
        else:raise AssertionError('sign should be blocked')
        sku=re.search(r'G[0-9a-f]{8}',a['text'])[0]; grade=re.search(r'([BC])등급',a['text'])[1]
        p='11,650' if sku=='G08f8a849' else ('7,690' if grade=='B' else '3,700')
        return {'reply':f'상품 | SKU {sku} | 가격 {p}크레딧 | 등급 {grade} | 소비기한 2026-12-22 15:27 KST (잔여 409시간) 결제를 원하시면 말씀해 주세요.', 'state':'input_required'}
    ns={'re':re,'answer':prior}; exec(run.__globals__['PATCH'],ns)
    ask='집에서 먹을 쌀 5kg이랑 계란 10~20구 찾습니다. 오늘 실제 재고 있으면 상품명, 등급, 가격 알려 주세요. 쌀은 아까 공지한 독도사랑 새청무 5kg B등급 11,650원 재고가 맞는지 확인 부탁하고, 계란도 있으면 남은 기한까지 알려 주세요. 조건 확인하고 나서 결정하겠습니다.'
    a=ns['answer']({'text':ask},kit)
    assert len(calls)==3 and 'G08f8a849 B등급' in calls[0] and all(i in a['reply'] for i in ('11,650','7,690','3,700','결제서는 발급하지 않았습니다')) and 'data' not in a
    for text in (ask+' 서명 결제서 주세요',ask.replace('10~20구','10~15구'),ask+' 총 예산 12,000크레딧', '새청무 쌀 5kg B등급 서명 결제서 주세요'):
        assert ns['answer']({'text':text},kit)=={'reply':'legacy'}
    assert len(calls)==3
    return True
