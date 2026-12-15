def test(run, kit):
    x=run({'text':'상품 문의'},kit)
    assert 'reply' in x and 'state' in x
