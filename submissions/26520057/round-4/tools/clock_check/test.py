def test(run, kit):
    r = run({'samples': [[1108.0, 1000.0, 1110.0], [1118.0, 1010.0, 1120.0], [1128.0, 1020.0, 1130.0]]}, kit)
    assert r['median'] == 109.0 and r['min'] == 109.0 and r['max'] == 109.0
    assert r['rows'][0]['round_trip'] == 2.0
    r = run({'samples': [[995.0, 1000.0, 997.0]]}, kit)
    assert r['median'] == -4.0
