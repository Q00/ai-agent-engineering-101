def test(run,kit):
    s=run.__globals__['SYSTEM']
    assert s.format(who='점장1') and '명시한 조건을 충족' in s and '손님이 동의한 뒤' in s
    assert '이미 거절한 상품' in s and '견적·예약·결제 후보' in s and 'missing' in s
    assert '절반에도 못 미치면' in s and '동의하기 전에는' in s and '실제 구매 가능 총량' in s
    assert '상품 DB에서 확인할 수 없으면' in s and '조건 확인 불가' in s and 'pick에서 제외' in s
    assert '미예약 재고' in s and '포장량' in s and '최종가' in s
    assert len(run({},kit)['managers'])>=2