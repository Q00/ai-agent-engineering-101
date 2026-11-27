def test(run, kit):
    r = run({'name': 'a2a_new', 'dest': 'x_test.py', 'force': True}, kit)
    assert r['ok'] and r['len'] > 100, r
    r2 = run({'name': 'a2a_new', 'dest': 'x_test.py'}, kit)
    assert r2['ok'] is False
