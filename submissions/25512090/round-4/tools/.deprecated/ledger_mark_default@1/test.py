def test(run, kit):
    fx = [{'borrower': 'golmok', 'address': '0x70E708A7264E1F4E98ACB3D313BE1815841FD616', 'principal': 500, 'status': 'outstanding'}, {'borrower': 'yms979', 'status': 'outstanding'}]
    r = run({'fixture': fx}, kit)
    assert r.get('ok') is True, r
    assert r['entry']['status'] == 'defaulted', r
    assert fx[1]['status'] == 'outstanding', fx
    r2 = run({'fixture': [{'borrower': 'other'}]}, kit)
    assert r2.get('ok') is False, r2
    return True
