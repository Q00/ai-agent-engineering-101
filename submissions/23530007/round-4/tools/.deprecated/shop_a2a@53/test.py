def test(run, kit):
    o = run({'_silt': 1}, kit)
    assert o['sil'].get('reply') == ' ' and o['off'] and o['co'] and o['ops']
    assert o['q1'] and o['q2'] and o['q3']
    s = run({'_sugt': 1}, kit)
    assert s['none']