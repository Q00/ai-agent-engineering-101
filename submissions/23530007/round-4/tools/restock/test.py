def test(run, kit):
    r = run({}, kit)
    assert not (isinstance(r, dict) and r.get('error') == 'no REP'), r
    assert run({'_t': ['food', 'A', 3, ['A']]}, kit)['n'] == 2
    assert run({'_t': ['food', 'B', 3, ['A']]}, kit)['n'] == 1
    assert run({'_t': ['food', 'A', 3, []]}, kit)['n'] == 1
    assert run({'_t': ['goods', 'A', 3, ['A']]}, kit)['n'] == 3