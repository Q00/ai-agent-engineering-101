def test(run, kit):
    r = run({'dry_run': True}, kit)
    assert isinstance(r, dict)
    assert r.get('ok') is True
    return True
