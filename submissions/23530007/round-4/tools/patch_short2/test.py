def test(run, kit):
    s, n = run.__globals__['patch']("END = 'a'\nEND2 = 'b'\nx=1")
    assert n == 2 and 'yms979만 적으시면' in s