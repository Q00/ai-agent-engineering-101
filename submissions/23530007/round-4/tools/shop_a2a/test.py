def test(run, kit):
    o = run({'_pmt': 1}, kit)
    assert o['held'] and o['lower'] and o['floor'], o
    s = run({'_silt': 1}, kit)
    assert s['off'] and s['co'] and s['q1'] and s['q3'], s