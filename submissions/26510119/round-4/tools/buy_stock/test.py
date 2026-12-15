def test(run, kit):
    r = run({'sku': '', 'qty': 0}, kit)
    assert isinstance(r, dict) and 'error' in r
    r2 = run({'sku': 'X', 'qty': 99}, kit)
    assert isinstance(r2, dict) and 'error' in r2
    return True
