def test(run, kit):
    r = run({}, kit)
    assert r['status'] in ('dry_ok', 'already'), r