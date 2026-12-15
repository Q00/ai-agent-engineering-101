def test(run, kit):
    out = run({'sku': 'x', 'qty': 0}, kit)
    assert isinstance(out, dict)
    assert out.get('ok') is False
    return True
