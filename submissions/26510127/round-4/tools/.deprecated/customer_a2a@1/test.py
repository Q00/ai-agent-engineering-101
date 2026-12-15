def test(run, kit):
    r=run({'text':'가격과 재고 알려주세요'},kit)
    assert r.get('state')=='completed'
    assert run({'text':'복잡한 협업 제안'},kit).get('defer') is True
