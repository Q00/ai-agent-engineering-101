def test(run, kit):
    assert run({'text':'확인','claimed_from':'test'},kit)['text']