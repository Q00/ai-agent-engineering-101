def test(run, kit):
    r = run({'selftest': True}, kit)
    assert r == {'selftest': True}
