def test(run, kit):
    r = run({}, kit)
    o = r['r']
    assert list(o[0]) == [1, 'leader_text', 'L'], o
    assert list(o[1]) == [2, 'text', 'T'], o
    assert list(o[2]) == [0, 'clear_text', 'C'], o
    assert list(o[3]) == [0, 'clear_text', 'C'], o
    assert o[4] is None, o
    assert list(o[5]) == [1, 'leader_text', 'L'], o
    assert r['tick'] and r['v8'] and r['nb'], r
    fp = r['fp']
    assert len(fp) == 20 and fp[-1]['prices'] == {'Gx': 100, 'Gy': 200} and fp[-1]['t'] == 1795753393, fp[-1]