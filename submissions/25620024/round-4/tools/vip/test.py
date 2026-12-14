def test(run, kit):
    r = run({'customer': '한 번도 안 온 손님-zz'}, kit)
    assert r == {'ok': True, 'vip': None, 'memo': ''}                             # nothing on file: nothing invented
