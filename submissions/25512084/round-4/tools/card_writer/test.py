def test(run,kit):
    r=run({'mode':'read'},kit)
    assert r.get('ok') is True, r
    r2=run({'mode':'write','description':'테스트 카드'},kit)
    assert r2.get('ok') is True and r2.get('size',0)>0, r2
    r3=run({'mode':'read'},kit)
    assert r3['card'].get('description')=='테스트 카드', r3
