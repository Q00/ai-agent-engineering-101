def test(run, kit):
    r = run({'items': ['leaderboard']}, kit)
    assert 'leaderboard' in r
