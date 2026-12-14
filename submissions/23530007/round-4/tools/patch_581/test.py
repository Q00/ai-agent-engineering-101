def test(run, kit):
    r = run({'apply': False}, kit)
    assert r['status'] in ('ok dry', 'already', 'no match')