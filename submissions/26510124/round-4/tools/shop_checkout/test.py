def test(run, kit):
    # This official local smoke test exercises argument rejection only: no stock,
    # network, signing, or sale is simulated or asserted.
    r = run({'unit_id': '', 'order_id': '', 'sku': '', 'price': 0}, kit)
    assert r['status'] == 'rejected'
    assert 'checkout_jwt' not in r
