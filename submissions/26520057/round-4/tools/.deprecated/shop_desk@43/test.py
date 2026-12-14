def test(run, kit):
    assert run({'text':'문의','claimed_from':'test'},kit)['text']