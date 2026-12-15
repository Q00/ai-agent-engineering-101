def test(run,kit):
    import re
    src="BUY=re.compile(r'(구매|결제|살게)',re.I)\nif not (BUY.search(q) and not m.COND.search(q)):\n    pass\nif not (BUY.search(q) and not m.COND.search(q)):\n    pass\n"
    r=run({'source':src},kit)
    assert r.get('ok'), r
    assert r['count']==2, r
    assert r['added_strong'] is True, r
    q='한상궁 총각김치 C등급 5,200크레딧이면 지금 바로 살게요'
    BUY=re.compile(r'(구매|결제|살게)',re.I)
    COND=re.compile(r'(이면|라면)',re.I)
    S=re.compile(r'(살게|살게요|사겠|사겠습니다|구매하겠|구매할게|구매합니다|결제하겠|결제할게|바로\s*살|주문할게|주문합니다)',re.I)
    assert BUY.search(q) and COND.search(q) and S.search(q)
    assert (BUY.search(q) and (not COND.search(q) or S.search(q)))
    q2='김치 있나요? 정보만 알려주세요'
    assert not S.search(q2)
