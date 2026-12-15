def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert 'ok' in r
    r2 = run({'show':'names'}, kit)
    assert 'functions' in r2 or r2.get('ok') is False
    return True
