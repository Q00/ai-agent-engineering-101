def test(run, kit):
    out = run({'sku': 'x', 'qty': 0, 'max_total': 1}, kit)
    assert 'error' in out
    out2 = run({'sku': 'x', 'qty': 1}, kit)
    assert 'error' in out2
