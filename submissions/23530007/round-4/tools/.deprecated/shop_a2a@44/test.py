def test(run, kit):
    assert callable(run)
    r = run({'text': '', 'claimed_from': 't'}, kit)
    assert isinstance(r, dict)
