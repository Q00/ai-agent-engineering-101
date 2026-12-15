def test(run, kit):
    r = run({}, kit)
    assert r['to'] == '0x734C6779877041A1C61d4Bc28De95E80246E1935'
    assert r['wei'] == 7235 * 10**15
    assert r['ok'] == (not r['exists'])
