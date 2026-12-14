def test(run, kit):
    o = run({'_pmt': 1}, kit)
    assert o['price'] < 1000 and o['cp'] == o['price'] and o['n'] == 1, o