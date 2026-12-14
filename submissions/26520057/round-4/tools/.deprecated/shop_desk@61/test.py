def test(run, kit):
    assert run({'text':'없는 상품','claimed_from':'test'},kit)['text']