def test(run, kit):
    r = run({'host': 'market.ourolabs.ai'}, kit)
    assert isinstance(r, dict)
    return True
