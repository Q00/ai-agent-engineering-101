def test(run, kit):
    r = run({'sku': 'G0746760c', 'qty': 0, 'max_total': 100}, kit)
    assert isinstance(r, dict) and 'error' in r
    r2 = run({'sku': 'G0746760c', 'qty': 1}, kit)
    assert isinstance(r2, dict) and 'error' in r2
    return True
