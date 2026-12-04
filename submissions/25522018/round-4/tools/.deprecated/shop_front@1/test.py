def test(run, kit):
    r=run({'text':'상품 있나요?'},kit)
    assert r.get('defer') is True
