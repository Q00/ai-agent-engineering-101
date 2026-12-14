def test(run, kit):
    assert isinstance(run({'text':'상품 있나요?','claimed_from':'test'},kit),dict)
