def test(run, kit):
    assert 'error' in run({'sku': '', 'qty': 1}, kit)
    assert run({'sku': 'x', 'qty': 1}, kit).get('tested') is True
