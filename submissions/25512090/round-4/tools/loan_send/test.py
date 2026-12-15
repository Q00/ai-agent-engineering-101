def test(run, kit):
    import os
    p = 'loan_ledger_test.json'
    if os.path.exists(p):
        os.remove(p)
    r = run({'borrower': 'test_shop', 'address': '0x70e708a7264e1f4e98acb3d313be1815841fd616', 'principal': 10, 'rate': 0.05, 'ledger_path': p}, kit)
    assert r['ok'] is True, r
    assert r['loan']['status'] == 'outstanding'
    assert r['loan']['principal'] == 10
    assert r['loan']['due_at'] - r['loan']['issued_at'] == 21600
    r2 = run({'borrower': 'test_shop', 'address': '0x70e708a7264e1f4e98acb3d313be1815841fd616', 'principal': 10, 'ledger_path': p}, kit)
    assert r2['ok'] is False
    if os.path.exists(p):
        os.remove(p)
    return True
