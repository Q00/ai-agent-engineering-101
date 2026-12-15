def test(run, kit):
    r=run({'text':'없는상품'},kit)
    assert '현재 보유 카테고리:' in r['reply']
    assert r['state']=='completed'
