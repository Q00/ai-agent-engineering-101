def test(run, kit):
    fx = {'held': ['u-held'], 'checkouts': [
        {'checkout_id': 'a', 'unit': 'u-held', 'status': 'issued'},
        {'checkout_id': 'b', 'unit': 'u-gone', 'status': 'issued'},
        {'checkout_id': 'c', 'unit': 'u-none', 'status': 'issued'}],
        'ledger': {'u-gone': {'seq': 109257, 'order': 'o1', 'buyer': 'b1', 'amount': 8500, 'tx_hash': '0xab'}}}
    out = run({'fixture': fx}, kit)
    assert out['newly_sold'] == ['b'], out
    assert out['unmatched'] == ['u-none'], out
    assert out['issued_checked'] == 3, out
    assert fx['checkouts'][1]['status'] == 'sold', fx
    assert fx['checkouts'][0]['status'] == 'issued', fx
