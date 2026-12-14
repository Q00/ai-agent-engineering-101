def test(run, kit):
    o = run({'_silt': 1}, kit)
    assert o['sil'].get('reply') == ' ', o
    assert o['off'] and o['co'] and o['ops'] and o['q3'], o
    assert o['q1'] and o['q2'], o
    assert o['skip'] and o['noskip'], o
    p = run({'_sugt': 1}, kit)
    assert p['none'], p
