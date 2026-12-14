def test(run, kit):
    assert isinstance(run({'text':'문의','claimed_from':'test'},kit),dict)