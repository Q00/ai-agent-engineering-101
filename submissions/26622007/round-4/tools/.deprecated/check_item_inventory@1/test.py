def test(run, kit):
    if kit.testing:
        return
    out = run({'sku':'G159be1f8'}, kit)
    assert out.get('ok') is True and isinstance(out.get('items'), list)
