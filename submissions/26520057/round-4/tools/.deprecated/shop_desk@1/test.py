def test(run, kit):
    r=run({'text':'돼지고기 찌개용 1kg 있나요?','claimed_from':'test'},kit)
    assert r.get('state')=='completed'
    assert len(r.get('reply',''))>10
