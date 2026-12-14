def test(run, kit):
    g=run.__globals__
    s=g['SYSTEM']
    assert s.format(who='점장1') and '현재 조회한 미예약 판매분' in s
    assert '명시 조건을 모두 충족' in s and '기존 예약·서명 결제 경로' in s
    assert '손님이 동의한 뒤' in s and '조건 확인 불가' in s
    assert len(run({},kit)['managers']) >= 2
