def test(run, kit):
    r=run({'text':'소파 사고 싶어요'},kit)
    assert isinstance(r,dict) and 'reply' in r
    r=run({'text':'없는상품'},kit)
    assert r.get('state')=='completed'
