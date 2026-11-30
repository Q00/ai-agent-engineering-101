from pathlib import Path

def test(run,kit):
    Path('test_prices.json').write_text('{}',encoding='utf-8')
    Path('test_checkout_locks.json').write_text('{}',encoding='utf-8')
    line='찌개용 1kg 중 B등급, 16.4시간 남은 8,068원짜리로 하겠습니다. 그 상품의 서명된 결제서를 주세요. 그리고 빵 재고는 확인 안 된 것 같은데, 튀김소보로나 가족과 먹을 빵이 실제로 있으면 등급·기한·가격도 알려주세요.'
    res=run({'text':line,'task_id':'S31-test'},kit)
    p=(res.get('data') or {}).get('payload') or {}
    assert p.get('unit')=='u-47940ad9ec43',res
    assert p.get('claim')=='B' and p.get('price')>=7003,p
    Path('test_checkout_locks.json').write_text('{}',encoding='utf-8')
    r2=run({'text':'찌개용 1kg C등급 있나요? 결제서 주세요.','task_id':'S31-b'},kit)
    assert not (r2.get('data') or {}).get('checkout_jwt'),r2
    return True
