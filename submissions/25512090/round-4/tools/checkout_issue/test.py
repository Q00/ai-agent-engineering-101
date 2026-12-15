def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert 'error' in out
    out2 = run({'sku': ''}, kit)
    assert isinstance(out2, dict) and 'error' in out2
    out3 = run({'sku': 'NO_SUCH_SKU_XYZ'}, kit)
    assert isinstance(out3, dict) and 'error' in out3
    return True
