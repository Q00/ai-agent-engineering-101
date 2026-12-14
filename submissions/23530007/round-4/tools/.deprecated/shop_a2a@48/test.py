def test(run, kit):
    r = run({'_pmt': 1}, kit)
    assert r['price'] < 1000 and r['cp'] == r['price'] and r['n'] == 1, r
