def test(run, kit):
    out = run({'sku': 'x', 'qty': 0, 'max_total': 1}, kit)
    assert isinstance(out, dict)
    assert out.get('ok') is False
    out2 = run({'sku': '', 'qty': 1, 'max_total': 0}, kit)
    assert out2.get('ok') is False
    return True
